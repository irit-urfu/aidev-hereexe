import threading
import uuid

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import TestCase, TransactionTestCase

from saving.models import WriteReceipt
from saving.services import KeyReusedError, commit, make_fingerprint, parse_idempotency_key

User = get_user_model()


class SavingUnitTests(TestCase):
    def test_parse_idempotency_key_accepts_uuid_and_rejects_invalid(self):
        valid = uuid.uuid4()
        self.assertEqual(parse_idempotency_key(str(valid)), valid)
        self.assertIsNone(parse_idempotency_key(None))
        self.assertIsNone(parse_idempotency_key(""))
        self.assertIsNone(parse_idempotency_key("not-a-uuid"))

    def test_make_fingerprint_differs_on_method_path_or_body(self):
        f1 = make_fingerprint("POST", "/api/v1/trips", b'{"title":"London"}')
        f2 = make_fingerprint("PATCH", "/api/v1/trips", b'{"title":"London"}')
        f3 = make_fingerprint("POST", "/api/v1/trips/1", b'{"title":"London"}')
        f4 = make_fingerprint("POST", "/api/v1/trips", b'{"title":"Paris"}')
        self.assertEqual(len({f1, f2, f3, f4}), 4)


class SavingCommitTests(TransactionTestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="saver@example.com",
            password="password123",
        )

    def test_commit_replays_same_key_and_fingerprint_without_reexecuting(self):
        key = uuid.uuid4()
        fp = make_fingerprint("POST", "/api/v1/trips", b'{"title":"London"}')
        calls = 0
        expected_id = uuid.uuid4()

        def op():
            nonlocal calls
            calls += 1
            return 201, expected_id

        r1 = commit(self.user.pk, key, op, fp)
        r2 = commit(self.user.pk, key, op, fp)

        self.assertEqual(calls, 1)
        self.assertEqual(r1.status, 201)
        self.assertEqual(r1.result_id, expected_id)
        self.assertFalse(r1.replayed)
        self.assertEqual(r2.status, 201)
        self.assertEqual(r2.result_id, expected_id)
        self.assertTrue(r2.replayed)
        self.assertEqual(WriteReceipt.objects.filter(actor=self.user, key=key).count(), 1)

    def test_commit_rejects_different_fingerprint_with_key_reused(self):
        key = uuid.uuid4()
        fp1 = make_fingerprint("POST", "/api/v1/trips", b'{"title":"London"}')
        fp2 = make_fingerprint("POST", "/api/v1/trips", b'{"title":"Paris"}')
        expected_id = uuid.uuid4()

        commit(self.user.pk, key, lambda: (201, expected_id), fp1)
        with self.assertRaises(KeyReusedError):
            commit(self.user.pk, key, lambda: (201, uuid.uuid4()), fp2)

    def test_commit_rolls_back_receipt_when_operation_fails(self):
        key = uuid.uuid4()
        fp = make_fingerprint("POST", "/api/v1/trips", b'{"title":"London"}')

        def failing_op():
            raise RuntimeError("db failure")

        with self.assertRaises(RuntimeError):
            commit(self.user.pk, key, failing_op, fp)

        self.assertFalse(WriteReceipt.objects.filter(actor=self.user, key=key).exists())

    def test_concurrent_commit_same_key_executes_once(self):
        key = uuid.uuid4()
        fp = make_fingerprint("POST", "/api/v1/trips", b'{"title":"London"}')
        barrier = threading.Barrier(2, timeout=5)
        lock = threading.Lock()
        executions = 0
        results = []
        errors = []
        created_id = uuid.uuid4()

        def worker():
            nonlocal executions
            close_old_connections()
            try:
                barrier.wait()

                def op():
                    nonlocal executions
                    with lock:
                        executions += 1
                    return 201, created_id

                results.append(commit(self.user.pk, key, op, fp))
            except Exception as exc:  # pragma: no cover - diagnostic
                errors.append(exc)
            finally:
                close_old_connections()

        t1 = threading.Thread(target=worker)
        t2 = threading.Thread(target=worker)
        t1.start()
        t2.start()
        t1.join(timeout=10)
        t2.join(timeout=10)

        self.assertEqual(errors, [])
        self.assertEqual(executions, 1)
        self.assertEqual(len(results), 2)
        self.assertEqual({r.result_id for r in results}, {created_id})
        self.assertEqual(WriteReceipt.objects.filter(actor=self.user, key=key).count(), 1)
