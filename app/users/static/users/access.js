function readCsrfToken(root = document) {
    const input = root.querySelector('input[name="csrfmiddlewaretoken"]');
    if (input && input.value) {
        return input.value;
    }
    const match = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return match ? decodeURIComponent(match[1]) : "";
}

const form = document.querySelector("[data-auth-form]");

if (form) {
    const submit = form.querySelector('button[type="submit"]');
    const initialLabel = submit.textContent;
    const message = form.querySelector("[data-form-error]");
    const fieldMessages = form.querySelectorAll("[data-field-error]");

    function showMessage(text) {
        message.hidden = false;
        message.textContent = text;
    }

    function showFieldErrors(fields) {
        let firstError;
        for (const fieldMessage of fieldMessages) {
            const name = fieldMessage.dataset.fieldError;
            if (fields[name]) {
                const input = form.elements.namedItem(name);
                input.setAttribute("aria-invalid", "true");
                fieldMessage.hidden = false;
                fieldMessage.textContent = fields[name];
                firstError ??= input;
            }
        }
        firstError?.focus();
    }

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (submit.disabled) {
            return;
        }

        message.hidden = true;
        for (const fieldMessage of fieldMessages) {
            fieldMessage.hidden = true;
            form.elements.namedItem(fieldMessage.dataset.fieldError).removeAttribute("aria-invalid");
        }

        const values = new FormData(form);
        const csrfToken = values.get("csrfmiddlewaretoken");
        values.delete("csrfmiddlewaretoken");
        let resultLabel = initialLabel;
        submit.disabled = true;
        submit.textContent = form.dataset.pending;
        try {
            const response = await fetch(form.action, {
                method: "POST",
                headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken },
                body: JSON.stringify(Object.fromEntries(values)),
            });
            if (response.ok) {
                window.location.assign(form.dataset.success);
            } else if (response.status === 401 || response.status === 422) {
                const { error } = await response.json();
                if (error.fields) {
                    showFieldErrors(error.fields);
                } else {
                    showMessage(error.message);
                }
            } else {
                showMessage(form.dataset.failure);
                resultLabel = "Повторить";
            }
        } catch {
            showMessage(form.dataset.failure);
            resultLabel = "Повторить";
        } finally {
            submit.disabled = false;
            submit.textContent = resultLabel;
        }
    });
}

document.querySelectorAll("[data-demo-login]").forEach((button) => {
    button.addEventListener("click", async () => {
        if (button.disabled) {
            return;
        }
        const url = button.dataset.demoUrl || "/api/v1/auth/demo";
        const errorTarget = button.dataset.demoError
            ? document.querySelector(button.dataset.demoError)
            : document.querySelector("[data-demo-status]");
        const labelEl = button.querySelector("[data-demo-label]") || button;
        const initialText = labelEl.textContent;
        const csrfToken = readCsrfToken(button.closest("form") || document);

        if (errorTarget) {
            errorTarget.hidden = true;
            errorTarget.textContent = "";
        }
        button.disabled = true;
        labelEl.textContent = "Открываем поездки…";
        try {
            const response = await fetch(url, {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": csrfToken,
                },
                body: "{}",
            });
            if (response.ok) {
                const data = await response.json().catch(() => ({}));
                window.location.assign(data.redirect || "/trips/");
                return;
            }
            if (errorTarget) {
                errorTarget.hidden = false;
                errorTarget.textContent = "Не удалось открыть демо-режим. Повторите попытку";
            }
        } catch {
            if (errorTarget) {
                errorTarget.hidden = false;
                errorTarget.textContent = "Не удалось открыть демо-режим. Повторите попытку";
            }
        } finally {
            button.disabled = false;
            labelEl.textContent = initialText;
        }
    });
});

const logoutForm = document.getElementById("logout-form");
if (logoutForm) {
    const logoutBtn = document.getElementById("logout-button");
    const logoutStatus = document.getElementById("logout-status");
    logoutForm.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (logoutBtn?.disabled) {
            return;
        }
        if (logoutStatus) {
            logoutStatus.hidden = true;
            logoutStatus.textContent = "";
        }
        const initialText = logoutBtn ? logoutBtn.textContent : "Выйти";
        if (logoutBtn) {
            logoutBtn.disabled = true;
            logoutBtn.textContent = "Выходим…";
        }
        try {
            const response = await fetch(logoutForm.dataset.logoutUrl || "/api/v1/auth/logout", {
                method: "POST",
                credentials: "same-origin",
                headers: {
                    "Content-Type": "application/json",
                    "X-CSRFToken": readCsrfToken(logoutForm),
                },
                body: "{}",
            });
            if (response.ok || response.status === 204) {
                window.location.assign("/login/");
                return;
            }
            if (logoutStatus) {
                logoutStatus.hidden = false;
                logoutStatus.textContent = "Не удалось выйти из аккаунта. Повторите попытку";
            }
        } catch {
            if (logoutStatus) {
                logoutStatus.hidden = false;
                logoutStatus.textContent = "Не удалось выйти из аккаунта. Повторите попытку";
            }
        } finally {
            if (logoutBtn) {
                logoutBtn.disabled = false;
                logoutBtn.textContent = initialText;
            }
        }
    });
}

const menuToggle = document.getElementById("mobile-menu-toggle");
const primaryNav = document.getElementById("primary-nav");
if (menuToggle && primaryNav) {
    menuToggle.addEventListener("click", () => {
        const isOpen = primaryNav.classList.toggle("nav-links--open");
        menuToggle.setAttribute("aria-expanded", String(isOpen));
        menuToggle.textContent = isOpen ? "Закрыть" : "Меню";
    });
}
