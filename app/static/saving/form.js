export function generateIdempotencyKey() {
    if (window.crypto && typeof window.crypto.randomUUID === "function") {
        return window.crypto.randomUUID();
    }
    const bytes = new Uint8Array(16);
    window.crypto.getRandomValues(bytes);
    bytes[6] = (bytes[6] & 0x0f) | 0x40;
    bytes[8] = (bytes[8] & 0x3f) | 0x80;
    const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function getCsrfToken() {
    const input = document.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input && input.value) {
        return input.value;
    }
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
}

export function attachDirtyGuard(form, cancelButton, cancelHref) {
    let dirty = false;

    const markDirty = () => {
        dirty = true;
    };

    form.addEventListener("input", markDirty);
    form.addEventListener("change", markDirty);

    const beforeUnloadHandler = (event) => {
        if (!dirty) {
            return;
        }
        event.preventDefault();
        event.returnValue = "";
    };
    window.addEventListener("beforeunload", beforeUnloadHandler);

    const unsavedDialog = document.getElementById("unsaved-changes-dialog");
    const stayBtn = document.getElementById("unsaved-stay-btn");
    const leaveBtn = document.getElementById("unsaved-leave-btn");
    let pendingLeaveHref = cancelHref;

    function openUnsavedDialog(targetHref) {
        pendingLeaveHref = targetHref || cancelHref;
        if (unsavedDialog && typeof unsavedDialog.showModal === "function") {
            unsavedDialog.showModal();
            stayBtn?.focus();
            return;
        }
        if (window.confirm("Есть несохранённые изменения. Выйти без сохранения?")) {
            dirty = false;
            window.location.assign(pendingLeaveHref);
        }
    }

    function closeUnsavedDialog() {
        if (unsavedDialog && unsavedDialog.open) {
            unsavedDialog.close();
        }
        const firstField = form.querySelector("input:not([type='hidden']), select, textarea");
        firstField?.focus();
    }

    if (unsavedDialog) {
        stayBtn?.addEventListener("click", closeUnsavedDialog);
        leaveBtn?.addEventListener("click", () => {
            dirty = false;
            if (unsavedDialog.open) {
                unsavedDialog.close();
            }
            window.location.assign(pendingLeaveHref);
        });
        unsavedDialog.addEventListener("click", (event) => {
            if (event.target === unsavedDialog) {
                closeUnsavedDialog();
            }
        });
        unsavedDialog.addEventListener("cancel", (event) => {
            event.preventDefault();
            closeUnsavedDialog();
        });
    }

    if (cancelButton) {
        cancelButton.addEventListener("click", (event) => {
            event.preventDefault();
            if (dirty) {
                openUnsavedDialog(cancelHref);
                return;
            }
            dirty = false;
            window.location.assign(cancelHref);
        });
    }

    document.addEventListener("click", (event) => {
        if (!dirty || event.defaultPrevented || event.button !== 0) {
            return;
        }
        if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
            return;
        }
        const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
        if (!link || (link.target && link.target !== "_self") || link.hasAttribute("download")) {
            return;
        }
        const rawHref = link.getAttribute("href") || "";
        if (!rawHref || rawHref.startsWith("#") || rawHref.startsWith("javascript:")) {
            return;
        }
        event.preventDefault();
        openUnsavedDialog(link.href);
    });

    return {
        isDirty: () => dirty,
        clear: () => {
            dirty = false;
        },
    };
}

export async function submitIdempotentJson({
    url,
    method,
    payload,
    idempotencyKey,
    submitButton,
    busyLabel,
    idleLabel,
}) {
    if (submitButton) {
        submitButton.disabled = true;
        submitButton.textContent = busyLabel || "Сохраняем…";
    }

    try {
        const response = await fetch(url, {
            method,
            credentials: "same-origin",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": getCsrfToken(),
                "Idempotency-Key": idempotencyKey,
            },
            body: payload === null ? "" : JSON.stringify(payload),
        });
        let data = null;
        try {
            data = await response.json();
        } catch {
            data = null;
        }
        return { ok: response.ok, status: response.status, data, networkError: false };
    } catch {
        return { ok: false, status: 0, data: null, networkError: true };
    } finally {
        if (submitButton) {
            submitButton.disabled = false;
            submitButton.textContent = idleLabel || "Сохранить";
        }
    }
}
