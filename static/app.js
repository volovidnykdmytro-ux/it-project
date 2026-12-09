document.addEventListener("DOMContentLoaded", () => {
    const tableSelect = document.getElementById("table_id");
    const dateInput = document.getElementById("booking_date");
    const startSelect = document.getElementById("start_time");
    const durationSelect = document.getElementById("duration_hours");
    const submitBtn = document.getElementById("submit-btn");

    document.querySelectorAll(".select-table-btn").forEach(btn => {
        btn.addEventListener("click", () => {
            tableSelect.value = btn.dataset.id;
            document.querySelectorAll(".table-card").forEach(c => c.classList.remove("selected"));
            btn.closest(".table-card").classList.add("selected");
            refreshQuoteAndSchedule();
            document.getElementById("booking-section").scrollIntoView({behavior: "smooth"});
        });
    });

    async function refreshQuoteAndSchedule() {
        const tableId = tableSelect.value;
        const date = dateInput.value;
        const startTime = startSelect.value;
        const duration = durationSelect.value;

        // 1. Quote
        const qRes = await fetch(`/api/quote?table_id=${tableId}&date=${date}&start_time=${startTime}&duration=${duration}`);
        const qData = await qRes.json();
        const priceEl = document.getElementById("quote-price");
        const breakEl = document.getElementById("quote-breakdown");
        const statusEl = document.getElementById("quote-status");

        if (qRes.ok) {
            priceEl.textContent = `${qData.pricing.total_price.toFixed(0)} грн`;
            breakEl.textContent = `Час: ${startTime}–${qData.end_time} | День: ${qData.pricing.day_hours} год (${qData.pricing.day_cost} грн), Вечір: ${qData.pricing.evening_hours} год (${qData.pricing.evening_cost} грн)`;
            if (qData.available) {
                statusEl.className = "quote-status ok";
                statusEl.textContent = "✓ Стіл вільний на обраний час (з урахуванням 15-хв буфера)";
                submitBtn.disabled = false;
            } else {
                statusEl.className = "quote-status bad";
                statusEl.textContent = `✕ ${qData.message}`;
                submitBtn.disabled = true;
            }
        }

        // 2. Daily Schedule
        const sRes = await fetch(`/api/availability?date=${date}`);
        const sData = await sRes.json();
        const listEl = document.getElementById("schedule-list");
        if (!sData.bookings || sData.bookings.length === 0) {
            listEl.innerHTML = `<div class="muted">На ${date} усі столи повністю вільні!</div>`;
        } else {
            listEl.innerHTML = sData.bookings.map(b => `
                <div class="slot-item">
                    <div><strong>${b.table_name}</strong><br><small class="muted">Код: ${b.booking_code}</small></div>
                    <div><strong>${b.start_time} – ${b.end_time}</strong><br><small class="muted">+15 хв буфер</small></div>
                </div>
            `).join("");
        }
    }

    [tableSelect, dateInput, startSelect, durationSelect].forEach(el => {
        el.addEventListener("change", refreshQuoteAndSchedule);
    });

    document.getElementById("booking-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fb = document.getElementById("form-feedback");
        fb.textContent = "";
        const payload = {
            table_id: tableSelect.value,
            booking_date: dateInput.value,
            start_time: startSelect.value,
            duration_hours: durationSelect.value,
            customer_name: document.getElementById("customer_name").value,
            customer_phone: document.getElementById("customer_phone").value
        };

        const res = await fetch("/api/bookings", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(payload)
        });
        const data = await res.json();
        if (!res.ok) {
            fb.className = "feedback error";
            fb.textContent = data.error || "Не вдалося створити бронювання.";
            return;
        }

        const b = data.booking;
        document.getElementById("modal-code").textContent = b.booking_code;
        document.getElementById("modal-details").textContent =
            `${b.table_name} • ${b.booking_date}, ${b.start_time}–${b.end_time} • До сплати в клубі: ${b.pricing.total_price} грн`;
        document.getElementById("confirm-modal").classList.remove("hidden");
        document.getElementById("booking-form").reset();
        dateInput.value = b.booking_date;
        refreshQuoteAndSchedule();
    });

    document.getElementById("close-modal-btn").addEventListener("click", () => {
        document.getElementById("confirm-modal").classList.add("hidden");
    });

    document.getElementById("lookup-btn").addEventListener("click", async () => {
        const code = document.getElementById("lookup-code").value.trim();
        const resBox = document.getElementById("lookup-result");
        if (!code) return;

        const res = await fetch(`/api/bookings/lookup?code=${encodeURIComponent(code)}`);
        const data = await res.json();
        if (!res.ok) {
            resBox.innerHTML = `<div class="feedback error">${data.error}</div>`;
            return;
        }
        const b = data.booking;
        resBox.innerHTML = `
            <div class="quote-box">
                <strong>${b.booking_code} — ${b.table_name} (${b.status})</strong>
                <div class="quote-sub">Дата: ${b.booking_date}, час: ${b.start_time}–${b.end_time} | Сума: ${b.total_price} грн</div>
                ${b.status === 'Confirmed' ? `
                <div class="lookup-row" style="margin-top:10px;">
                    <input type="tel" id="cancel-phone" placeholder="Ваш телефон для скасування">
                    <button type="button" class="btn-xs danger" onclick="cancelBooking('${b.booking_code}')">Скасувати гру</button>
                </div>` : ''}
            </div>
        `;
    });

    window.cancelBooking = async (code) => {
        const phone = document.getElementById("cancel-phone").value;
        const res = await fetch("/api/bookings/cancel", {
            method: "POST",
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({booking_code: code, customer_phone: phone})
        });
        const data = await res.json();
        const resBox = document.getElementById("lookup-result");
        if (!res.ok) {
            resBox.innerHTML += `<div class="feedback error" style="margin-top:8px;">${data.error}</div>`;
            return;
        }
        resBox.innerHTML = `<div class="feedback ok">Бронювання ${code} успішно скасовано.</div>`;
        refreshQuoteAndSchedule();
    };

    refreshQuoteAndSchedule();
});
