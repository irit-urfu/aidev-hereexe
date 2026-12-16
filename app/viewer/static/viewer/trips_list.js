const STATUS_LABELS = {
    current: "Текущая",
    upcoming: "Предстоящая",
    completed: "Завершённая",
};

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

function createCheckSvg() {
    const svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("width", "13");
    svg.setAttribute("height", "13");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("fill", "none");
    svg.setAttribute("stroke", "currentColor");
    svg.setAttribute("stroke-width", "3");
    svg.setAttribute("stroke-linecap", "round");
    svg.setAttribute("stroke-linejoin", "round");
    svg.setAttribute("aria-hidden", "true");
    const poly = document.createElementNS(SVG_NS, "polyline");
    poly.setAttribute("points", "20 6 9 17 4 12");
    svg.appendChild(poly);
    return svg;
}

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

function formatShortDayRu(isoDate) {
    const months = ["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"];
    const [, m, d] = isoDate.split("-");
    return `${Number(d)} ${months[Number(m) - 1] || m}`;
}

function countDaysInclusive(startIso, endIso) {
    const start = new Date(`${startIso}T00:00:00Z`);
    const end = new Date(`${endIso}T00:00:00Z`);
    const diff = Math.round((end - start) / 86400000) + 1;
    if (!Number.isFinite(diff) || diff < 1) {
        return "1 дн.";
    }
    return `${diff} дн.`;
}

function setHeroToday() {
    const el = document.getElementById("hero-today");
    if (!el) return;
    try {
        const formatted = new Intl.DateTimeFormat("ru-RU", {
            weekday: "long",
            day: "numeric",
            month: "long",
            year: "numeric",
        }).format(new Date());
        el.textContent = formatted.charAt(0).toUpperCase() + formatted.slice(1);
    } catch {
        // Keep fallback label
    }
}

const listEl = document.getElementById("trips-list");
const statusEl = document.getElementById("trips-status");
const previewEl = document.getElementById("trip-preview");
const searchInput = document.getElementById("trips-search");
const viewerTz = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

let allTrips = [];
let activeStatusFilter = "all";
let quickMode = "all";
let searchQuery = "";
let selectedPreviewId = null;

function formatTripsCount(count) {
    const mod10 = count % 10;
    const mod100 = count % 100;
    if (mod10 === 1 && mod100 !== 11) {
        return `${count} поездка`;
    }
    if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) {
        return `${count} поездки`;
    }
    return `${count} поездок`;
}

function updateSummaryBar(trips) {
    const countEl = document.getElementById("summary-trips-count");
    const heroCountEl = document.getElementById("trips-count");
    const nextEl = document.getElementById("summary-next-trip");
    const budgetEl = document.getElementById("summary-total-budget");
    const spentEl = document.getElementById("summary-total-spent");

    if (countEl) {
        countEl.textContent = String(trips.length);
    }
    if (heroCountEl) {
        heroCountEl.textContent = formatTripsCount(trips.length);
    }

    if (nextEl) {
        const active = trips.find((t) => t.status === "current") || trips.find((t) => t.status === "upcoming") || trips[0];
        nextEl.textContent = active ? active.title : "Нет поездок";
    }

    let totalBudget = 0n;
    let hasBudget = false;
    let totalSpent = 0n;
    for (const t of trips) {
        if (t.budgetKop !== null && t.budgetKop !== undefined) {
            totalBudget += BigInt(t.budgetKop);
            hasBudget = true;
        }
        if (t.spentKop) {
            totalSpent += BigInt(t.spentKop);
        }
    }

    if (budgetEl) {
        budgetEl.textContent = hasBudget ? formatRubles(totalBudget.toString()) : "Не задан";
    }
    if (spentEl) {
        spentEl.textContent = formatRubles(totalSpent.toString());
    }
}

function resetPreview() {
    if (!previewEl) return;
    selectedPreviewId = null;
    previewEl.textContent = "";
    const empty = document.createElement("p");
    empty.className = "empty-state";
    empty.textContent = "Выберите поездку для краткого просмотра";
    previewEl.appendChild(empty);
}

async function loadPreview(tripId) {
    if (!previewEl) return;
    selectedPreviewId = tripId;
    previewEl.hidden = false;
    previewEl.textContent = "Загружаем поездку…";
    try {
        const resp = await fetch(`/api/v1/trips/${tripId}?viewerTz=${encodeURIComponent(viewerTz)}`, {
            credentials: "same-origin",
        });
        if (!resp.ok) {
            previewEl.textContent = "";
            const err = document.createElement("p");
            err.className = "form-banner form-banner--error";
            err.textContent = "Не удалось загрузить краткий просмотр";
            const retryBtn = document.createElement("button");
            retryBtn.type = "button";
            retryBtn.className = "secondary-button btn-xs";
            retryBtn.textContent = "Повторить";
            retryBtn.addEventListener("click", () => loadPreview(tripId));
            previewEl.append(err, retryBtn);
            return;
        }
        const detail = await resp.json();
        previewEl.textContent = "";

        const summaryHead = document.createElement("div");
        summaryHead.style.marginBottom = "16px";

        const tripName = document.createElement("h3");
        tripName.textContent = detail.title;

        const dates = document.createElement("p");
        dates.className = "ticket-row__sub";
        dates.textContent = `${formatDateRu(detail.startDate)}–${formatDateRu(detail.endDate)} · Расходы: ${formatRubles(detail.spentKop)} · Остаток: ${formatRubles(detail.remainingKop)}`;

        summaryHead.append(tripName, dates);
        previewEl.appendChild(summaryHead);

        const places = detail.places || [];
        if (places.length === 0) {
            const empty = document.createElement("p");
            empty.className = "empty-state";
            empty.textContent = "В маршруте пока нет мест";
            previewEl.appendChild(empty);
        } else {
            const rail = document.createElement("div");
            rail.className = "itinerary-rail";

            for (const place of places.slice(0, 2)) {
                const node = document.createElement("div");
                node.className = "itinerary-node";

                const dot = document.createElement("span");
                dot.className = "itinerary-node__dot";
                dot.appendChild(createCheckSvg());

                const body = document.createElement("div");
                body.className = "itinerary-node__body";

                const title = document.createElement("p");
                title.className = "itinerary-node__title";
                title.textContent = `${formatShortDayRu(place.date)} — ${place.title}`;

                const v = place.visit || {};
                const userDate = v.userStartDate && v.userStartDate !== place.date ? `${formatDateRu(v.userStartDate)} ` : "";
                let userEnd = "";
                if (v.userEndTime) {
                    const userEndDate = v.userEndDate && v.userEndDate !== v.userStartDate ? `${formatDateRu(v.userEndDate)} ` : "";
                    userEnd = `–${userEndDate}${v.userEndTime}`;
                }
                const localEnd = place.endTime ? `–${place.endTime}` : "";
                const meta = document.createElement("p");
                meta.className = "itinerary-node__meta";
                meta.textContent = `${userDate}${v.userStartTime || place.startTime}${userEnd} (${place.startTime}${localEnd}, ${place.timeZone})`;

                body.append(title, meta);
                node.append(dot, body);
                rail.appendChild(node);
            }
            previewEl.appendChild(rail);
            if (places.length > 2) {
                const more = document.createElement("p");
                more.className = "ticket-row__sub";
                more.textContent = `Всего мест в маршруте: ${places.length}`;
                previewEl.appendChild(more);
            }
        }

        const footer = document.createElement("div");
        footer.className = "preview-footer";

        const budgetText = document.createElement("span");
        budgetText.className = "ticket-row__sub";
        budgetText.textContent = `Бюджет: ${formatRubles(detail.budgetKop)}`;

        const footerActions = document.createElement("div");
        footerActions.className = "ticket-row__actions";

        const closeBtn = document.createElement("button");
        closeBtn.type = "button";
        closeBtn.className = "secondary-button btn-xs";
        closeBtn.textContent = "Закрыть";
        closeBtn.addEventListener("click", resetPreview);

        const openLink = document.createElement("a");
        openLink.className = "primary-button btn-xs";
        openLink.href = `/trips/${detail.id}/`;
        openLink.textContent = "Открыть поездку";

        footerActions.append(closeBtn, openLink);
        footer.append(budgetText, footerActions);
        previewEl.appendChild(footer);
    } catch {
        previewEl.textContent = "";
        const err = document.createElement("p");
        err.className = "form-banner form-banner--error";
        err.textContent = "Не удалось загрузить краткий просмотр";
        const retryBtn = document.createElement("button");
        retryBtn.type = "button";
        retryBtn.className = "secondary-button btn-xs";
        retryBtn.textContent = "Повторить";
        retryBtn.addEventListener("click", () => loadPreview(tripId));
        previewEl.append(err, retryBtn);
    }
}

function renderTripsList() {
    if (!listEl || !statusEl) return;

    const q = searchQuery.trim().toLowerCase();
    const filtered = allTrips.filter((trip) => {
        if (quickMode === "active" && trip.status === "completed") {
            return false;
        }
        if (activeStatusFilter !== "all" && trip.status !== activeStatusFilter) {
            return false;
        }
        if (q && !trip.title.toLowerCase().includes(q)) {
            return false;
        }
        return true;
    });

    if (allTrips.length === 0) {
        statusEl.hidden = false;
        statusEl.textContent = "Пока нет поездок. Создайте первую поездку, чтобы собрать маршрут и расходы";
        listEl.textContent = "";
        return;
    }

    if (filtered.length === 0) {
        statusEl.hidden = false;
        statusEl.textContent = "По выбранным фильтрам поездок не найдено";
        listEl.textContent = "";
        return;
    }

    statusEl.hidden = true;
    listEl.textContent = "";

    for (const trip of filtered) {
        const card = document.createElement("article");
        card.className = "ticket-row";

        const eyebrow = document.createElement("div");
        eyebrow.className = "ticket-row__eyebrow";

        const dateRange = document.createElement("span");
        dateRange.className = "ticket-row__date";
        dateRange.textContent = `${formatDateRu(trip.startDate)} — ${formatDateRu(trip.endDate)}`;

        const badge = document.createElement("span");
        badge.className = `status-badge status-badge--${trip.status || "upcoming"}`;
        badge.textContent = STATUS_LABELS[trip.status] || trip.status;

        eyebrow.append(dateRange, badge);

        const body = document.createElement("div");
        body.className = "ticket-row__body";

        // Left: Emblem + Title
        const main = document.createElement("div");
        main.className = "ticket-row__main";

        const emblem = document.createElement("span");
        emblem.className = "ticket-emblem";
        emblem.setAttribute("aria-hidden", "true");
        emblem.textContent = (trip.title || "П").trim().slice(0, 2).toUpperCase();

        const titleWrap = document.createElement("div");
        const title = document.createElement("h3");
        title.className = "ticket-row__title";
        const link = document.createElement("a");
        link.href = `/trips/${trip.id}/`;
        link.textContent = trip.title;
        title.appendChild(link);

        const sub = document.createElement("p");
        sub.className = "ticket-row__sub";
        sub.textContent = `${formatShortDayRu(trip.startDate)} — ${formatShortDayRu(trip.endDate)}`;

        titleWrap.append(title, sub);
        main.append(emblem, titleWrap);

        // Center: Flight-path connector
        const connector = document.createElement("div");
        connector.className = "route-connector";

        const connTop = document.createElement("span");
        connTop.className = "route-connector__top";
        connTop.textContent = countDaysInclusive(trip.startDate, trip.endDate);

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
        connBottom.textContent = STATUS_LABELS[trip.status] || trip.status;

        connector.append(connTop, connLine, connBottom);

        // Right: Amount + Action pills
        const right = document.createElement("div");
        right.className = "ticket-row__right";

        const amount = document.createElement("p");
        amount.className = "ticket-row__amount";
        amount.textContent = formatRubles(trip.budgetKop);

        const spentSub = document.createElement("p");
        spentSub.className = "ticket-row__amount-sub";
        spentSub.textContent = `Расходы: ${formatRubles(trip.spentKop)}`;

        const actions = document.createElement("div");
        actions.className = "ticket-row__actions";

        const briefBtn = document.createElement("button");
        briefBtn.type = "button";
        briefBtn.className = "secondary-button btn-xs";
        briefBtn.textContent = "Кратко";
        briefBtn.addEventListener("click", () => loadPreview(trip.id));

        const openA = document.createElement("a");
        openA.className = "primary-button btn-xs";
        openA.href = `/trips/${trip.id}/`;
        openA.textContent = "Открыть поездку";

        actions.append(briefBtn, openA);
        right.append(amount, spentSub, actions);

        body.append(main, connector, right);
        card.append(eyebrow, body);
        listEl.appendChild(card);
    }
}

function wireControls() {
    if (searchInput) {
        searchInput.addEventListener("input", () => {
            searchQuery = searchInput.value;
            renderTripsList();
        });
    }

    document.querySelectorAll("[data-status-filter]").forEach((btn) => {
        btn.addEventListener("click", () => {
            activeStatusFilter = btn.dataset.statusFilter || "all";
            document.querySelectorAll("[data-status-filter]").forEach((b) => {
                b.classList.toggle("filter-chip--active", b === btn);
            });
            renderTripsList();
        });
    });

    document.querySelectorAll("[data-quick-mode]").forEach((btn) => {
        btn.addEventListener("click", () => {
            quickMode = btn.dataset.quickMode || "all";
            document.querySelectorAll("[data-quick-mode]").forEach((b) => {
                b.classList.toggle("segmented-bar__btn--active", b === btn);
            });
            renderTripsList();
        });
    });
}

let controlsWired = false;

function showTripsLoadError() {
    if (!statusEl) return;
    statusEl.hidden = false;
    statusEl.textContent = "";
    const msg = document.createElement("span");
    msg.textContent = "Не удалось загрузить поездки";
    const retryBtn = document.createElement("button");
    retryBtn.type = "button";
    retryBtn.className = "secondary-button btn-xs";
    retryBtn.style.marginLeft = "12px";
    retryBtn.textContent = "Повторить";
    retryBtn.addEventListener("click", loadTrips);
    statusEl.append(msg, retryBtn);
}

async function loadTrips() {
    setHeroToday();
    if (!controlsWired) {
        wireControls();
        controlsWired = true;
    }
    if (!listEl || !statusEl) {
        return;
    }
    statusEl.hidden = false;
    statusEl.textContent = "Загружаем поездки…";
    try {
        const resp = await fetch(`/api/v1/trips?viewerTz=${encodeURIComponent(viewerTz)}`, {
            credentials: "same-origin",
        });
        if (!resp.ok) {
            showTripsLoadError();
            return;
        }
        const data = await resp.json();
        allTrips = data.trips || [];
        updateSummaryBar(allTrips);
        renderTripsList();
    } catch {
        showTripsLoadError();
    }
}

loadTrips();
