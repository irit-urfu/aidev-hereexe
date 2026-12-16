import { attachDirtyGuard, generateIdempotencyKey, submitIdempotentJson } from "../../static/saving/form.js";

function parseRubles(raw) {
    const trimmed = raw.trim().replace(/\s+/g, "").replace(",", ".");
    if (!trimmed) {
        return { ok: true, value: null };
    }
    if (!/^\d+(?:\.\d{1,2})?$/.test(trimmed)) {
        return { ok: false, error: "Бюджет должен быть неотрицательным числом с точностью до копейки" };
    }
    const [whole, frac = ""] = trimmed.split(".");
    return { ok: true, value: BigInt(whole) * 100n + BigInt(frac.padEnd(2, "0")) };
}

function formatRublesBigInt(kop) {
    const neg = kop < 0n;
    const abs = neg ? -kop : kop;
    const s = abs.toString().padStart(3, "0");
    const whole = s.slice(0, -2).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
    const frac = s.slice(-2);
    return `${neg ? "−" : ""}${whole},${frac}\u00a0₽`;
}

const form = document.getElementById("budget-form");
if (form) {
    const spentKop = BigInt(form.dataset.spentKop || "0");
    document.getElementById("current-spent-label").textContent = formatRublesBigInt(spentKop);

    const cancelBtn = document.getElementById("budget-cancel");
    const clearBtn = document.getElementById("budget-clear");
    const submitBtn = document.getElementById("budget-submit");
    const statusBanner = document.getElementById("form-status");
    const prelimRow = document.getElementById("preliminary-row");
    const prelimValue = document.getElementById("preliminary-remaining");
    const overWarning = document.getElementById("budget-over-warning");
    const dirtyGuard = attachDirtyGuard(form, cancelBtn, form.dataset.cancelUrl || "/trips/");

    let currentKey = generateIdempotencyKey();
    let lastPayloadJson = "";

    function updatePreview() {
        const parsed = parseRubles(form.budgetRub.value);
        if (!parsed.ok || parsed.value === null) {
            prelimRow.hidden = true;
            overWarning.hidden = true;
            return;
        }
        const remaining = parsed.value - spentKop;
        prelimRow.hidden = false;
        prelimValue.textContent = formatRublesBigInt(remaining);
        if (remaining < 0n) {
            overWarning.hidden = false;
            overWarning.textContent = `Расходы превышают бюджет на ${formatRublesBigInt(-remaining)}`;
        } else {
            overWarning.hidden = true;
        }
    }

    form.budgetRub.addEventListener("input", updatePreview);
    updatePreview();

    async function sendBudget(budgetKopStrOrNull) {
        form.querySelector('[data-error-for="budgetKop"]').textContent = "";
        statusBanner.hidden = true;

        const payload = { budgetKop: budgetKopStrOrNull };
        const payloadJson = JSON.stringify(payload);
        if (payloadJson !== lastPayloadJson) {
            currentKey = generateIdempotencyKey();
            lastPayloadJson = payloadJson;
        }

        const result = await submitIdempotentJson({
            url: form.dataset.submitUrl,
            method: "PUT",
            payload,
            idempotencyKey: currentKey,
            submitButton: submitBtn,
            busyLabel: "Сохраняем…",
            idleLabel: "Сохранить",
        });

        if (result.ok) {
            dirtyGuard.clear();
            window.location.assign(form.dataset.cancelUrl || "/trips/");
            return;
        }
        if (result.status === 422 && result.data?.error?.fields?.budgetKop) {
            form.querySelector('[data-error-for="budgetKop"]').textContent = result.data.error.fields.budgetKop;
            return;
        }
        statusBanner.hidden = false;
        statusBanner.textContent =
            result.networkError || result.status === 409
                ? "Результат сохранения неизвестен. Повторите запрос"
                : "Не удалось сохранить. Введённые данные сохранены в форме";
        submitBtn.textContent = "Повторить";
    }

    clearBtn.addEventListener("click", () => {
        form.budgetRub.value = "";
        updatePreview();
        sendBudget(null);
    });

    form.addEventListener("submit", (event) => {
        event.preventDefault();
        const parsed = parseRubles(form.budgetRub.value);
        if (!parsed.ok) {
            form.querySelector('[data-error-for="budgetKop"]').textContent = parsed.error;
            return;
        }
        sendBudget(parsed.value === null ? null : parsed.value.toString());
    });
}
