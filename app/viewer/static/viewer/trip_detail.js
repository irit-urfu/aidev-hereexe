import { generateIdempotencyKey, getCsrfToken } from "../../static/saving/form.js";

const SVG_NS = "http://www.w3.org/2000/svg";

function createPlaneSvg() {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("width", "15");
    svg.setAttribute("height", "15");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "currentColor");
    svg.setAttribute("aria-hidden", "true");
    const path = document.createElementNS(SVG_NS, "path");
    path.setAttribute(
        "d",
        "M21 16v-2l-8-5V3.5c0-.83-.67-1.5-1.5-1.5S10 2.67 10 3.5V9l-8 5v2l8-2.5V19l-2 1.5V22l3.5-1 3.5 1v-1.5L13 19v-5.5l8 2.5z"
    );
    path.setAttribute("transform", "rotate(90 12 12)");
    svg.appendChild(path);
    return svg;
}

const root = document.getElementById("trip-detail-root");
if (root) {
    const tripId = root.dataset.tripId;
    const viewerTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

    let allExpenses = [];
    let activeCategoryFilter = "all";

    function formatRubles(kopStr) {
        if (kopStr === null || kopStr === undefined) {
            return "Бюджет не задан";
        }
        const str = String(kopStr);
        const neg = str.startsWith("-");
        const digits = neg ? str.slice(1) : str;
        const padded = digits.padStart(3, "0");
        const whole = padded.slice(0, -2);
        const frac = padded.slice(-2);
        const grouped = whole.replace(/\B(?=(\d{3})+(?!\d))/g, "\u00a0");
        return `${neg ? "−" : ""}${grouped},${frac}\u00a0₽`;
    }

    function formatDateRu(isoDate) {
        const [y, m, d] = isoDate.split("-");
        return `${d}.${m}.${y}`;
    }

    const detailStatus = document.getElementById("detail-status");
    const detailLoading = document.getElementById("detail-loading");
    const resetOrderBtn = document.getElementById("reset-order-btn");
    const actionDialog = document.getElementById("action-dialog");
    const actionDialogTitle = document.getElementById("action-dialog-title");
    const actionDialogText = document.getElementById("action-dialog-text");
    const actionDialogError = document.getElementById("action-dialog-error");
    const actionDialogCancel = document.getElementById("action-dialog-cancel");
    const actionDialogConfirm = document.getElementById("action-dialog-confirm");

    let activeDeleteState = null;

    function closeDeleteDialog() {
        const trigger = activeDeleteState?.trigger || null;
        activeDeleteState = null;
        if (actionDialog && actionDialog.open) {
            actionDialog.close();
        }
        if (actionDialogError) {
            actionDialogError.hidden = true;
        }
        if (actionDialogConfirm) {
            actionDialogConfirm.disabled = false;
            actionDialogConfirm.textContent = actionDialogConfirm.dataset.idleLabel || "Удалить";
        }
        if (actionDialogCancel) {
            actionDialogCancel.disabled = false;
        }
        if (trigger && typeof trigger.focus === "function") {
            trigger.focus();
        }
    }

    function openDeleteDialog({ title, text, url, trigger, onSuccess }) {
        activeDeleteState = {
            url,
            trigger,
            onSuccess,
            idempotencyKey: generateIdempotencyKey(),
            busy: false,
        };
        if (actionDialogTitle) {
            actionDialogTitle.textContent = title;
        }
        if (actionDialogText) {
            actionDialogText.textContent = text || "";
            actionDialogText.hidden = !text;
        }
        if (actionDialogError) {
            actionDialogError.hidden = true;
            actionDialogError.textContent = "Не удалось удалить. Повторите попытку";
        }
        if (actionDialogConfirm) {
            actionDialogConfirm.disabled = false;
            actionDialogConfirm.textContent = actionDialogConfirm.dataset.idleLabel || "Удалить";
        }
        if (actionDialogCancel) {
            actionDialogCancel.disabled = false;
        }
        if (actionDialog && typeof actionDialog.showModal === "function") {
            actionDialog.showModal();
        }
    }

    if (actionDialog) {
        actionDialog.addEventListener("click", (event) => {
            if (event.target === actionDialog && !activeDeleteState?.busy) {
                closeDeleteDialog();
            }
        });
        actionDialog.addEventListener("cancel", (event) => {
            if (activeDeleteState?.busy) {
                event.preventDefault();
                return;
            }
            event.preventDefault();
            closeDeleteDialog();
        });
    }

    if (actionDialogCancel) {
        actionDialogCancel.addEventListener("click", () => {
            if (!activeDeleteState?.busy) {
                closeDeleteDialog();
            }
        });
    }

    if (actionDialogConfirm) {
        actionDialogConfirm.addEventListener("click", async () => {
            if (!activeDeleteState || activeDeleteState.busy) {
                return;
            }
            const state = activeDeleteState;
            state.busy = true;
            actionDialogConfirm.disabled = true;
            actionDialogConfirm.textContent = actionDialogConfirm.dataset.busyLabel || "Удаляем…";
            if (actionDialogCancel) {
                actionDialogCancel.disabled = true;
            }
            if (actionDialogError) {
                actionDialogError.hidden = true;
            }

            try {
                const resp = await fetch(state.url, {
                    method: "DELETE",
                    credentials: "same-origin",
                    headers: {
                        "X-CSRFToken": getCsrfToken(),
                        "Idempotency-Key": state.idempotencyKey,
                    },
                });
                if (resp.ok) {
                    state.busy = false;
                    const callback = state.onSuccess;
                    closeDeleteDialog();
                    if (callback) {
                        await callback();
                    }
                    return;
                }
                if (actionDialogError) {
                    actionDialogError.textContent = "Не удалось удалить. Повторите попытку";
                    actionDialogError.hidden = false;
                }
            } catch {
                if (actionDialogError) {
                    actionDialogError.textContent = "Не удалось удалить. Повторите попытку";
                    actionDialogError.hidden = false;
                }
            } finally {
                if (activeDeleteState === state) {
                    state.busy = false;
                    actionDialogConfirm.disabled = false;
                    actionDialogConfirm.textContent = actionDialogConfirm.dataset.retryLabel || "Повторить";
                    if (actionDialogCancel) {
                        actionDialogCancel.disabled = false;
                    }
                }
            }
        });
    }

    function showStatusError(msg, onRetry = null) {
        if (!detailStatus) {
            return;
        }
        detailStatus.hidden = false;
        detailStatus.textContent = "";
        const text = document.createElement("span");
        text.textContent = msg;
        detailStatus.appendChild(text);
        if (typeof onRetry === "function") {
            const retryBtn = document.createElement("button");
            retryBtn.type = "button";
            retryBtn.className = "secondary-button btn-xs";
            retryBtn.style.marginLeft = "12px";
            retryBtn.textContent = "Повторить";
            retryBtn.addEventListener("click", onRetry);
            detailStatus.appendChild(retryBtn);
        }
    }

    async function sendAction(url, method, payload = null, existingKey = null) {
        if (detailStatus) {
            detailStatus.hidden = true;
            detailStatus.textContent = "";
        }
        const key = existingKey || generateIdempotencyKey();
        const retry = () => sendAction(url, method, payload, key);
        try {
            const resp = await fetch(url, {
                method,
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": getCsrfToken(),
                    "Idempotency-Key": key,
                },
                body: payload === null ? "" : JSON.stringify(payload),
            });
            if (resp.ok) {
                await loadDetail();
            } else {
                showStatusError("Не удалось выполнить действие. Повторите попытку", retry);
            }
        } catch {
            showStatusError("Результат сохранения неизвестен. Повторите запрос", retry);
        }
    }

    function renderPlaces(places) {
        const container = document.getElementById("places-list");
        const countEl = document.getElementById("places-count-value");
        if (countEl) {
            countEl.textContent = String((places || []).length);
        }
        container.textContent = "";
        if (!places || places.length === 0) {
            const p = document.createElement("p");
            p.className = "empty-state";
            p.textContent = "В маршруте пока нет мест";
            container.appendChild(p);
            return;
        }
        places.forEach((place, idx) => {
            const card = document.createElement("article");
            card.className = "ticket-row";

            const eyebrow = document.createElement("div");
            eyebrow.className = "ticket-row__eyebrow";

            const dateSpan = document.createElement("span");
            dateSpan.className = "ticket-row__date";
            dateSpan.textContent = formatDateRu(place.date);

            const stepBadge = document.createElement("span");
            stepBadge.className = "status-badge status-badge--upcoming";
            stepBadge.textContent = `Точка ${idx + 1}`;

            eyebrow.append(dateSpan, stepBadge);

            const body = document.createElement("div");
            body.className = "ticket-row__body";

            const v = place.visit;
            const userDate = v.userStartDate !== place.date ? `${formatDateRu(v.userStartDate)} ` : "";
            let userEnd = "";
            if (v.userEndTime) {
                const userEndDate =
                    v.userEndDate && v.userEndDate !== v.userStartDate
                        ? `${formatDateRu(v.userEndDate)} `
                        : "";
                userEnd = `–${userEndDate}${v.userEndTime}`;
            }
            const localEnd = place.endTime ? `–${place.endTime}` : "";

            // Left: Icon + Place title + User time
            const main = document.createElement("div");
            main.className = "ticket-row__main";

            const emblem = document.createElement("span");
            emblem.className = "ticket-emblem";
            emblem.setAttribute("aria-hidden", "true");
            emblem.textContent = String(idx + 1).padStart(2, "0");

            const titleWrap = document.createElement("div");
            const title = document.createElement("h3");
            title.className = "ticket-row__title";
            title.textContent = place.title;

            const userTime = document.createElement("p");
            userTime.className = "ticket-row__sub";
            userTime.textContent = `${userDate}${v.userStartTime}${userEnd} (ваше время)`;

            titleWrap.append(title, userTime);
            main.append(emblem, titleWrap);

            // Center: Timezone route connector
            const connector = document.createElement("div");
            connector.className = "route-connector";

            const connTop = document.createElement("span");
            connTop.className = "route-connector__top";
            connTop.textContent = `${place.startTime}${localEnd}`;

            const connLine = document.createElement("div");
            connLine.className = "route-connector__line";
            const dot = document.createElement("span");
            dot.className = "route-connector__dot";
            const track = document.createElement("span");
            track.className = "route-connector__track";
            const plane = document.createElement("span");
            plane.className = "route-connector__plane";
            plane.appendChild(createPlaneSvg());
            connLine.append(dot, track, plane);

            const connBottom = document.createElement("span");
            connBottom.className = "route-connector__bottom";
            connBottom.textContent = place.timeZone;

            connector.append(connTop, connLine, connBottom);

            // Right: Action controls
            const right = document.createElement("div");
            right.className = "ticket-row__right";

            const actions = document.createElement("div");
            actions.className = "ticket-row__actions";

            const upBtn = document.createElement("button");
            upBtn.type = "button";
            upBtn.className = "secondary-button btn-xs";
            upBtn.textContent = "↑";
            upBtn.title = "Выше";
            upBtn.setAttribute("aria-label", `Поднять «${place.title}» выше`);
            upBtn.disabled = idx === 0;
            upBtn.addEventListener("click", () =>
                sendAction(`/api/v1/trips/${tripId}/places/${place.id}/move`, "POST", { direction: "up" })
            );

            const downBtn = document.createElement("button");
            downBtn.type = "button";
            downBtn.className = "secondary-button btn-xs";
            downBtn.textContent = "↓";
            downBtn.title = "Ниже";
            downBtn.setAttribute("aria-label", `Опустить «${place.title}» ниже`);
            downBtn.disabled = idx === places.length - 1;
            downBtn.addEventListener("click", () =>
                sendAction(`/api/v1/trips/${tripId}/places/${place.id}/move`, "POST", { direction: "down" })
            );

            const editA = document.createElement("a");
            editA.className = "primary-button btn-xs";
            editA.href = `/trips/${tripId}/places/${place.id}/edit/`;
            editA.textContent = "Изменить";

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "danger-button btn-xs";
            delBtn.textContent = "Удалить";
            delBtn.addEventListener("click", () => {
                openDeleteDialog({
                    title: `Удалить место «${place.title}»?`,
                    text: "",
                    url: `/api/v1/trips/${tripId}/places/${place.id}`,
                    trigger: delBtn,
                    onSuccess: loadDetail,
                });
            });

            actions.append(upBtn, downBtn, editA, delBtn);
            right.appendChild(actions);

            body.append(main, connector, right);
            card.append(eyebrow, body);

            if (place.description) {
                const desc = document.createElement("p");
                desc.className = "ticket-row__sub";
                desc.textContent = place.description;
                card.appendChild(desc);
            }

            for (const w of place.warnings || []) {
                const warn = document.createElement("p");
                warn.className = "form-banner form-banner--warn";
                warn.textContent =
                    w.code === "outside_period"
                        ? "Место выходит за даты поездки"
                        : `Посещение пересекается с местом «${w.placeTitle}»`;
                card.appendChild(warn);
            }

            container.appendChild(card);
        });
    }

    const CATEGORY_LABELS = {
        lodging: "проживание",
        food: "питание",
        transport: "транспорт",
        entertainment: "развлечения",
        other: "другое",
    };

    function renderExpenses(expenses) {
        const container = document.getElementById("expenses-list");
        container.textContent = "";
        const filtered =
            activeCategoryFilter === "all"
                ? expenses || []
                : (expenses || []).filter((e) => e.category === activeCategoryFilter);

        if (!expenses || expenses.length === 0) {
            const p = document.createElement("p");
            p.className = "empty-state";
            p.textContent = "Расходов пока нет";
            container.appendChild(p);
            return;
        }
        if (filtered.length === 0) {
            const p = document.createElement("p");
            p.className = "empty-state";
            p.textContent = "В этой категории расходов нет";
            container.appendChild(p);
            return;
        }

        for (const exp of filtered) {
            const card = document.createElement("article");
            card.className = "expense-item";

            const top = document.createElement("div");
            top.className = "expense-item__top";

            const left = document.createElement("div");
            const title = document.createElement("h3");
            title.textContent = exp.title;

            const cat = document.createElement("span");
            cat.className = "expense-item__cat";
            cat.textContent = CATEGORY_LABELS[exp.category] || exp.category;

            left.append(title, cat);

            const amount = document.createElement("span");
            amount.className = "expense-item__amount";
            amount.textContent = formatRubles(exp.amountKop);

            top.append(left, amount);

            const actions = document.createElement("div");
            actions.className = "ticket-row__actions";

            const editA = document.createElement("a");
            editA.className = "secondary-button btn-xs";
            editA.href = `/trips/${tripId}/expenses/${exp.id}/edit/`;
            editA.textContent = "Редактировать";

            const delBtn = document.createElement("button");
            delBtn.type = "button";
            delBtn.className = "danger-button btn-xs";
            delBtn.textContent = "Удалить";
            delBtn.addEventListener("click", () => {
                openDeleteDialog({
                    title: `Удалить расход «${exp.title}»?`,
                    text: "",
                    url: `/api/v1/trips/${tripId}/expenses/${exp.id}`,
                    trigger: delBtn,
                    onSuccess: loadDetail,
                });
            });

            actions.append(editA, delBtn);
            card.append(top, actions);
            container.appendChild(card);
        }
    }

    function updateBudgetProgress(detail) {
        const progressEl = document.getElementById("budget-progress");
        const fillEl = document.getElementById("budget-progress-fill");
        const pctEl = document.getElementById("budget-progress-pct");
        const remainingEl = document.getElementById("remaining-value");

        const hasBudget = detail.budgetKop !== null && detail.budgetKop !== undefined;
        const budgetKop = hasBudget ? BigInt(detail.budgetKop) : null;
        const spentKop = detail.spentKop ? BigInt(detail.spentKop) : 0n;
        const isOver = Boolean(detail.overKop && detail.overKop !== "0");

        if (remainingEl) {
            remainingEl.classList.remove("journey-metric__value--ok", "journey-metric__value--over");
            if (isOver) {
                remainingEl.classList.add("journey-metric__value--over");
            } else if (hasBudget) {
                remainingEl.classList.add("journey-metric__value--ok");
            }
        }

        if (!progressEl || !fillEl || !pctEl) {
            return;
        }

        if (budgetKop !== null && budgetKop > 0n) {
            const rawPct = Number((spentKop * 100n + budgetKop / 2n) / budgetKop);
            const clampedPct = Math.min(100, Math.max(0, rawPct));
            progressEl.hidden = false;
            fillEl.style.width = `${clampedPct}%`;
            fillEl.classList.toggle("budget-progress__fill--over", isOver);
            pctEl.textContent = `${rawPct}%`;
        } else {
            progressEl.hidden = true;
        }
    }

    document.querySelectorAll("[data-cat-filter]").forEach((btn) => {
        btn.addEventListener("click", () => {
            activeCategoryFilter = btn.dataset.catFilter || "all";
            document.querySelectorAll("[data-cat-filter]").forEach((b) => {
                b.classList.toggle("filter-chip--active", b === btn);
            });
            renderExpenses(allExpenses);
        });
    });

    async function loadDetail() {
        if (detailStatus) {
            detailStatus.hidden = true;
            detailStatus.textContent = "";
        }
        try {
            const resp = await fetch(`/api/v1/trips/${tripId}?viewerTz=${encodeURIComponent(viewerTz)}`, {
                credentials: "same-origin",
            });
            if (!resp.ok) {
                showStatusError("Не удалось загрузить поездку", loadDetail);
                return;
            }
            const detail = await resp.json();
            document.getElementById("budget-value").textContent = formatRubles(detail.budgetKop);
            document.getElementById("spent-value").textContent = formatRubles(detail.spentKop);
            document.getElementById("remaining-value").textContent = formatRubles(detail.remainingKop);
            updateBudgetProgress(detail);

            const overBanner = document.getElementById("overbudget-warning");
            if (detail.overKop && detail.overKop !== "0") {
                overBanner.hidden = false;
                overBanner.textContent = `Расходы превышают бюджет на ${formatRubles(detail.overKop)}`;
            } else {
                overBanner.hidden = true;
                overBanner.textContent = "";
            }
            allExpenses = detail.expenses || [];
            if (resetOrderBtn) {
                resetOrderBtn.hidden = !Boolean(detail.manualOrder);
            }
            renderPlaces(detail.places);
            renderExpenses(allExpenses);
        } catch {
            showStatusError("Не удалось загрузить поездку", loadDetail);
        } finally {
            if (detailLoading) {
                detailLoading.hidden = true;
            }
        }
    }

    if (resetOrderBtn) {
        const triggerResetOrder = async (existingKey = null) => {
            resetOrderBtn.disabled = true;
            if (detailStatus) {
                detailStatus.hidden = true;
                detailStatus.textContent = "";
            }
            const key = existingKey || generateIdempotencyKey();
            const retry = () => triggerResetOrder(key);
            try {
                const resp = await fetch(`/api/v1/trips/${tripId}/places/reset-order`, {
                    method: "POST",
                    credentials: "same-origin",
                    headers: {
                        "Content-Type": "application/json",
                        "X-CSRFToken": getCsrfToken(),
                        "Idempotency-Key": key,
                    },
                    body: JSON.stringify({}),
                });
                if (resp.ok) {
                    await loadDetail();
                } else {
                    showStatusError("Не удалось выполнить действие. Повторите попытку", retry);
                }
            } catch {
                showStatusError("Результат сохранения неизвестен. Повторите запрос", retry);
            } finally {
                resetOrderBtn.disabled = false;
            }
        };
        resetOrderBtn.addEventListener("click", () => {
            triggerResetOrder();
        });
    }

    const deleteTripBtn = document.getElementById("delete-trip-btn");
    if (deleteTripBtn) {
        deleteTripBtn.addEventListener("click", () => {
            const title = document.getElementById("trip-title")?.textContent || "";
            openDeleteDialog({
                title: `Удалить поездку «${title}»?`,
                text: "Поездка, её места и расходы будут удалены",
                url: `/api/v1/trips/${tripId}`,
                trigger: deleteTripBtn,
                onSuccess: () => {
                    window.location.assign("/trips/");
                },
            });
        });
    }

    loadDetail();
}
