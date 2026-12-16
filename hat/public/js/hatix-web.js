// Hatix public website (hat/www): menu, EN / AL toggle, reveal on scroll, guest forms.
// Plain script, no Frappe desk code: the website pages don't load the desk bundles.
(() => {
	const hatix = window.hatix || {};
	const YEAR = 60 * 60 * 24 * 365;

	const setLang = (lang) => {
		document.cookie = `preferred_language=${lang}; path=/; max-age=${YEAR}; SameSite=Lax`;
	};

	// A ?_lang= link sticks, like the toggle.
	const params = new URLSearchParams(location.search);
	if (["en", "sq"].includes(params.get("_lang"))) setLang(params.get("_lang"));

	document.querySelectorAll(".hx-lang [data-lang]").forEach((button) =>
		button.addEventListener("click", () => {
			if (button.dataset.lang === hatix.lang) return;
			setLang(button.dataset.lang);
			const url = new URL(location.href);
			url.searchParams.delete("_lang");
			location.replace(url);
		})
	);

	// Mobile menu
	const nav = document.querySelector("[data-nav]");
	const toggle = document.querySelector("[data-nav-toggle]");
	toggle?.addEventListener("click", () => {
		const open = nav.classList.toggle("open");
		toggle.setAttribute("aria-expanded", String(open));
	});

	// Reveal on scroll
	const reveals = document.querySelectorAll(".hx-reveal");
	if ("IntersectionObserver" in window) {
		const observer = new IntersectionObserver(
			(entries) =>
				entries.forEach((entry) => {
					if (!entry.isIntersecting) return;
					entry.target.classList.add("in");
					observer.unobserve(entry.target);
				}),
			{ rootMargin: "0px 0px -8% 0px" }
		);
		reveals.forEach((el) => observer.observe(el));
	} else {
		reveals.forEach((el) => el.classList.add("in"));
	}

	// Join form: client or distributor fields; a client's type and details follow its sector
	const joinForm = document.querySelector("[data-join]");
	const showFields = (group, on) => {
		group.hidden = !on;
		group
			.querySelectorAll("input, select, textarea")
			.forEach((field) => (field.disabled = !on));
	};
	const syncSector = () => {
		const sector = joinForm.querySelector("[data-sector]");
		const type = joinForm.querySelector("[data-type]");
		if (!sector || !type) return;
		const chosen = sector.selectedOptions[0];
		type.querySelectorAll("option[data-sector]").forEach((option) => {
			option.hidden = option.disabled =
				!!sector.value && option.dataset.sector !== sector.value;
		});
		if (type.selectedOptions[0]?.disabled) type.value = "";
		const client = !sector.closest("[data-for]").hidden;
		joinForm.querySelectorAll("[data-needs]").forEach((group) => {
			const flag = group.dataset.needs === "stars" ? "stars" : "seats";
			showFields(group, client && chosen?.dataset[flag] === "1");
		});
	};
	const syncJoin = () => {
		const as = joinForm.querySelector("input[name=join_as]:checked")?.value || "Client";
		joinForm
			.querySelectorAll("[data-for]")
			.forEach((group) => showFields(group, group.dataset.for === as));
		const name = joinForm.querySelector("[data-business-label]");
		if (name) name.textContent = name.dataset[as === "Client" ? "hotel" : "distributor"];
		syncSector();
	};
	if (joinForm) {
		joinForm
			.querySelectorAll("input[name=join_as]")
			.forEach((radio) => radio.addEventListener("change", syncJoin));
		joinForm.querySelector("[data-sector]")?.addEventListener("change", syncSector);
		joinForm.querySelector("[data-type]")?.addEventListener("change", (e) => {
			// Choosing a type first picks its sector
			const sector = joinForm.querySelector("[data-sector]");
			const of = e.target.selectedOptions[0]?.dataset.sector;
			if (of && sector && sector.value !== of) {
				sector.value = of;
				syncSector();
			}
		});
		syncJoin();
	}

	// Guest forms: POST to the whitelisted method in data-method, then show the thank-you block.
	const serverMessage = (data) => {
		try {
			const messages = JSON.parse(data._server_messages || "[]").map(
				(m) => JSON.parse(m).message
			);
			if (messages.length) return messages.join(" ");
		} catch (e) {
			/* fall through */
		}
		return null;
	};

	document.querySelectorAll("form[data-method]").forEach((form) => {
		const error = form.querySelector("[data-error]");
		const submit = form.querySelector("[type=submit]");
		form.addEventListener("submit", async (event) => {
			event.preventDefault();
			if (!form.reportValidity()) return;
			error.hidden = true;
			const label = submit.innerHTML;
			submit.disabled = true;
			submit.textContent = hatix.forms.sending;

			const body = Object.fromEntries(new FormData(form).entries());
			body.lang = hatix.lang;
			try {
				const response = await fetch(`/api/method/${form.dataset.method}`, {
					method: "POST",
					headers: {
						"Content-Type": "application/json",
						Accept: "application/json",
						"X-Frappe-CSRF-Token": hatix.csrf || "",
					},
					body: JSON.stringify(body),
				});
				const data = await response.json().catch(() => ({}));
				if (!response.ok) {
					throw new Error(
						response.status === 429
							? hatix.forms.too_many
							: serverMessage(data) || hatix.forms.error
					);
				}
				const done = document.querySelector(form.dataset.done);
				form.hidden = true;
				if (done) {
					done.hidden = false;
					done.scrollIntoView({ behavior: "smooth", block: "center" });
					done.querySelector("h2")?.focus();
				}
			} catch (e) {
				error.textContent = e.message || hatix.forms.error;
				error.hidden = false;
				submit.disabled = false;
				submit.innerHTML = label;
			}
		});
	});
})();
