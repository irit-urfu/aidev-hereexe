import { attachDirtyGuard, generateIdempotencyKey, getCsrfToken, submitIdempotentJson } from "../../static/saving/form.js";

const FIELD_ERROR_MAP = {
    startOffsetMinutes: "startTime",
    endOffsetMinutes: "endTime",
};

function formatDateRu(isoDate) {
    if (!isoDate || !isoDate.includes("-")) {
        return isoDate || "";
    }
    const [y, m, d] = isoDate.split("-");
    return `${d}.${m}.${y}`;
}

function formatOffsetHours(offsetMinutes) {
    const sign = offsetMinutes >= 0 ? "+" : "−";
    const abs = Math.abs(offsetMinutes);
    const h = Math.floor(abs / 60);
    const m = abs % 60;
    return m ? `UTC${sign}${h}:${String(m).padStart(2, "0")}` : `UTC${sign}${h}`;
}

const form = document.getElementById("place-form");
if (form) {
    const cancelBtn = document.getElementById("place-cancel");
    const submitBtn = document.getElementById("place-submit");
    const statusBanner = document.getElementById("form-status");
    const previewBanner = document.getElementById("place-preview-banner");
    const dirtyGuard = attachDirtyGuard(form, cancelBtn, form.dataset.cancelUrl || "/trips/");
    const viewerTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

    let currentKey = generateIdempotencyKey();
    let lastPayloadJson = "";
    let chosenStartOffset = null;
    let chosenEndOffset = null;

    function setFieldError(field, message) {
        const mapped = FIELD_ERROR_MAP[field] || field;
        const target = form.querySelector(`[data-error-for="${mapped}"]`);
        if (target) {
            target.textContent = message;
            return true;
        }
        return false;
    }

    function clearTimeErrors() {
        ["startTime", "endTime"].forEach((name) => {
            const target = form.querySelector(`[data-error-for="${name}"]`);
            if (target) {
                target.textContent = "";
            }
        });
        ["start-offset-options", "end-offset-options"].forEach((id) => {
            const container = document.getElementById(id);
            if (container) {
                container.textContent = "";
                container.hidden = true;
            }
        });
    }

    function renderOffsetOptions(options) {
        const renderOne = (containerId, list, onSelect) => {
            const container = document.getElementById(containerId);
            if (!container || !Array.isArray(list)) {
                return;
            }
            container.textContent = "";
            container.hidden = false;
            for (const opt of list) {
                const btn = document.createElement("button");
                btn.type = "button";
                btn.className = "secondary-button btn-xs";
                const utcLabel = formatOffsetHours(opt.offsetMinutes);
                btn.textContent = opt.userTime
                    ? `${utcLabel} — ${formatDateRu(opt.userDate)} ${opt.userTime} (ваше время)`
                    : utcLabel;
                btn.addEventListener("click", () => {
                    onSelect(opt.offsetMinutes);
                    lastPayloadJson = "";
                    refreshPreview();
                });
                container.appendChild(btn);
            }
        };
        if (options.startOffsetMinutes) {
            renderOne("start-offset-options", options.startOffsetMinutes, (val) => {
                chosenStartOffset = val;
            });
        }
        if (options.endOffsetMinutes) {
            renderOne("end-offset-options", options.endOffsetMinutes, (val) => {
                chosenEndOffset = val;
            });
        }
    }

    function buildPayload() {
        const payload = {
            title: form.title.value,
            date: form.date.value,
            timeZone: form.timeZone.value,
            startTime: form.startTime.value,
            endTime: form.endTime.value || null,
            description: form.description.value,
        };
        if (chosenStartOffset !== null) {
            payload.startOffsetMinutes = chosenStartOffset;
        }
        if (chosenEndOffset !== null) {
            payload.endOffsetMinutes = chosenEndOffset;
        }
        return payload;
    }

    async function refreshPreview() {
        if (!form.date.value || !form.startTime.value || !form.timeZone.value) {
            previewBanner.hidden = true;
            previewBanner.textContent = "";
            return;
        }
        const payload = buildPayload();
        if (form.dataset.placeId) {
            payload.placeId = form.dataset.placeId;
        }
        try {
            const resp = await fetch(
                `${form.dataset.previewUrl}?viewerTz=${encodeURIComponent(viewerTz)}`,
                {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken(),
                    },
                    body: JSON.stringify(payload),
                }
            );
            const data = await resp.json();
            clearTimeErrors();
            if (!resp.ok) {
                previewBanner.hidden = true;
                previewBanner.textContent = "";
                const err = data?.error;
                if (resp.status === 422 && err) {
                    if (err.code === "time_gap" && err.fields) {
                        Object.entries(err.fields).forEach(([field, message]) => {
                            if (!setFieldError(field, message)) {
                                statusBanner.hidden = false;
                                statusBanner.textContent = message;
                            }
                        });
                    } else if (err.code === "time_ambiguous" && err.options) {
                        statusBanner.hidden = false;
                        statusBanner.textContent = err.message;
                        renderOffsetOptions(err.options);
                    }
                }
                return;
            }
            statusBanner.hidden = true;
            const v = data.visit;
            let endPart = "";
            if (v.userEndTime) {
                const endDatePrefix =
                    v.userEndDate && v.userEndDate !== v.userStartDate
                        ? `${formatDateRu(v.userEndDate)} `
                        : "";
                endPart = `–${endDatePrefix}${v.userEndTime}`;
            }
            const messages = [
                `По вашему времени: ${formatDateRu(v.userStartDate)}, ${v.userStartTime}${endPart} (${v.viewerTz})`,
            ];
            for (const w of data.warnings || []) {
                if (w.code === "outside_period") {
                    messages.push("Место выходит за даты поездки");
                } else if (w.code === "overlap") {
                    messages.push(`Посещение пересекается с местом «${w.placeTitle}»`);
                }
            }
            previewBanner.hidden = false;
            previewBanner.textContent = messages.join(" · ");
        } catch {
            // Non-blocking preview
        }
    }

    ["date", "startTime", "endTime", "timeZone"].forEach((name) => {
        form[name].addEventListener("change", () => {
            chosenStartOffset = null;
            chosenEndOffset = null;
            refreshPreview();
        });
    });

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        form.querySelectorAll("[data-error-for]").forEach((el) => {
            el.textContent = "";
        });
        statusBanner.hidden = true;

        const payload = buildPayload();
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

        if (result.status === 422 && result.data && result.data.error) {
            const err = result.data.error;
            let unmappedMessage = "";
            if (err.fields) {
                Object.entries(err.fields).forEach(([field, message]) => {
                    if (!setFieldError(field, message) && !unmappedMessage) {
                        unmappedMessage = message;
                    }
                });
            }
            if (err.code === "time_ambiguous" && err.options) {
                statusBanner.hidden = false;
                statusBanner.textContent = err.message;
                renderOffsetOptions(err.options);
                // Re-query preview with viewerTz so options include user-timezone equivalents.
                refreshPreview();
            } else if (unmappedMessage || (!err.fields && err.message)) {
                statusBanner.hidden = false;
                statusBanner.textContent = unmappedMessage || err.message;
            }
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
