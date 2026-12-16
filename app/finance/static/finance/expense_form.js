import { attachDirtyGuard, generateIdempotencyKey, submitIdempotentJson } from "../../static/saving/form.js";

function parseExpenseRubles(raw) {
    const trimmed = raw.trim().replace(/\s+/g, "").replace(",", ".");
    if (!trimmed || !/^\d+(?:\.\d{1,2})?$/.test(trimmed)) {
        return { ok: false, error: "Укажите сумму с точностью до копейки" };
    }
    const [whole, frac = ""] = trimmed.split(".");
    const kop = BigInt(whole) * 100n + BigInt(frac.padEnd(2, "0"));
    if (kop < 1n || kop > 1000000000n) {
        return { ok: false, error: "Сумма должна быть больше 0 и не больше 10 000 000 ₽" };
    }
    return { ok: true, value: kop.toString() };
}

function formatRubles(kopBigInt) {
    const neg = kopBigInt < 0n;
    const digits = (neg ? -kopBigInt : kopBigInt).toString().padStart(3, "0");
    const whole = digits.slice(0, -2).replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
    const frac = digits.slice(-2);
    return `${neg ? "−" : ""}${whole},${frac}\u00a0₽`;
}

const form = document.getElementById("expense-form");
if (form) {
    const cancelBtn = document.getElementById("expense-cancel");
    const submitBtn = document.getElementById("expense-submit");
    const statusBanner = document.getElementById("form-status");
    const overbudgetWarning = document.getElementById("expense-overbudget-warning");
    const dirtyGuard = attachDirtyGuard(form, cancelBtn, form.dataset.cancelUrl || "/trips/");

    const rawBudget = form.dataset.budgetKop;
    const hasBudget = rawBudget !== undefined && rawBudget !== "";
    const budgetKop = hasBudget ? BigInt(rawBudget) : null;
    const spentKop = BigInt(form.dataset.spentKop || "0");
    const originalAmountKop = BigInt(form.dataset.originalAmountKop || "0");

    function updateOverbudgetPreview() {
        if (!overbudgetWarning || budgetKop === null) {
            return;
        }
        const parsed = parseExpenseRubles(form.amountRub.value);
        if (!parsed.ok) {
            overbudgetWarning.hidden = true;
            overbudgetWarning.textContent = "";
            return;
        }
        const projectedSpent = spentKop - originalAmountKop + BigInt(parsed.value);
        if (projectedSpent > budgetKop) {
            const over = projectedSpent - budgetKop;
            overbudgetWarning.hidden = false;
            overbudgetWarning.textContent = `Расходы превысят бюджет на ${formatRubles(over)} (итого ${formatRubles(projectedSpent)})`;
        } else {
            overbudgetWarning.hidden = true;
            overbudgetWarning.textContent = "";
        }
    }

    form.amountRub.addEventListener("input", updateOverbudgetPreview);
    updateOverbudgetPreview();

    let currentKey = generateIdempotencyKey();
    let lastPayloadJson = "";

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        form.querySelectorAll("[data-error-for]").forEach((el) => {
            el.textContent = "";
        });
        statusBanner.hidden = true;

        const parsedAmount = parseExpenseRubles(form.amountRub.value);
        if (!parsedAmount.ok) {
            form.querySelector('[data-error-for="amountKop"]').textContent = parsedAmount.error;
            return;
        }

        const payload = {
            title: form.title.value,
            amountKop: parsedAmount.value,
            category: form.category.value,
        };
        const payloadJson = JSON.stringify(payload);
        if (payloadJson !== lastPayloadJson) {
            currentKey = generateIdempotencyKey();
            lastPayloadJson = payloadJson;
        }

        const result = await submitIdempotentJson({
            url: form.dataset.submitUrl,
            method: form.dataset.submitMethod || "POST",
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
        if (result.status === 422 && result.data?.error?.fields) {
            Object.entries(result.data.error.fields).forEach(([field, msg]) => {
                const target = form.querySelector(`[data-error-for="${field}"]`);
                if (target) {
                    target.textContent = msg;
                }
            });
            return;
        }
        statusBanner.hidden = false;
        statusBanner.textContent =
            result.networkError || result.status === 409
                ? "Результат сохранения неизвестен. Повторите запрос"
                : "Не удалось сохранить. Введённые данные сохранены в форме";
        submitBtn.textContent = "Повторить";
    });
}
