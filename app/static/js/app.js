document.addEventListener("DOMContentLoaded", () => {
  // Mobile sidebar toggle
  const toggleBtn = document.getElementById("sidebarToggle");
  const sidebar = document.getElementById("appSidebar");
  const backdrop = document.getElementById("sidebarBackdrop");
  if (toggleBtn && sidebar && backdrop) {
    const closeSidebar = () => {
      sidebar.classList.remove("show");
      backdrop.classList.remove("show");
    };
    toggleBtn.addEventListener("click", () => {
      sidebar.classList.toggle("show");
      backdrop.classList.toggle("show");
    });
    backdrop.addEventListener("click", closeSidebar);
  }

  // Auto-dismiss non-danger alerts after 6s
  document.querySelectorAll(".alert-dismissible.auto-hide").forEach((el) => {
    setTimeout(() => {
      const inst = bootstrap.Alert.getOrCreateInstance(el);
      inst.close();
    }, 6000);
  });

  // Confirm dialogs for destructive POST forms
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (e) => {
      const msg = form.getAttribute("data-confirm");
      if (msg && !window.confirm(msg)) {
        e.preventDefault();
      }
    });
  });

  // Dynamic Appointment Booking Slot Picker
  const bookingRoot = document.getElementById("appointmentBookingForm");
  if (bookingRoot) {
    const deptSelect = document.getElementById("department_id");
    const docSelect = document.getElementById("doctor_id");
    const dateInput = document.getElementById("appointment_date");
    const hiddenSlotSelect = document.getElementById("time_slot");
    const slotGrid = document.getElementById("slotGrid");
    const slotStatus = document.getElementById("slotStatus");
    const docSummary = document.getElementById("selectedDoctorSummary");
    const currency = bookingRoot.dataset.currency || "₹";

    const updateDoctorSummary = (doctors) => {
      if (!docSummary) return;
      const doc = doctors.find((d) => String(d.id) === String(docSelect.value));
      if (!doc) {
        docSummary.classList.add("d-none");
        return;
      }
      docSummary.classList.remove("d-none");
      docSummary.innerHTML = `
        <div class="d-flex justify-content-between align-items-center flex-wrap gap-2">
          <div>
            <div class="fw-bold text-primary">${escapeHtml(doc.name)}</div>
            <div class="small text-muted">${escapeHtml(doc.specialization)} · Room ${escapeHtml(doc.room)}</div>
            <div class="small text-muted">Available: ${escapeHtml(doc.available_days)}</div>
          </div>
          <div class="text-end">
            <div class="small text-muted">Consultation Fee</div>
            <div class="fw-bold fs-5 text-dark tabular-nums">${currency}${Number(doc.fee).toFixed(2)}</div>
          </div>
        </div>`;
    };

    const loadSlots = async () => {
      const doctorId = docSelect.value;
      const apptDate = dateInput.value;
      slotGrid.innerHTML = "";
      hiddenSlotSelect.innerHTML = "";

      if (!doctorId || !apptDate) {
        slotStatus.textContent = "Choose a doctor and date to view available slots.";
        return;
      }

      slotStatus.innerHTML = `<span class="spinner-border spinner-border-sm me-1 text-primary"></span> Checking real-time availability...`;
      try {
        const res = await fetch(
          `/appointments/api/slots?doctor_id=${encodeURIComponent(doctorId)}&date=${encodeURIComponent(apptDate)}`
        );
        const data = await res.json();
        if (!data.available || !data.slots || data.slots.length === 0) {
          slotStatus.textContent = data.message || "No slots available for this date.";
          return;
        }

        let selectableCount = 0;
        const previousVal = hiddenSlotSelect.dataset.initial || "";
        data.slots.forEach((slot) => {
          if (slot.selectable) {
            selectableCount++;
            const opt = document.createElement("option");
            opt.value = slot.value;
            opt.textContent = slot.label;
            hiddenSlotSelect.appendChild(opt);
          }

          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "slot-btn";
          btn.textContent = slot.booked ? `${slot.label} (Booked)` : slot.label;
          btn.disabled = !slot.selectable;
          if (slot.selectable) {
            btn.addEventListener("click", () => {
              slotGrid.querySelectorAll(".slot-btn").forEach((b) => b.classList.remove("selected"));
              btn.classList.add("selected");
              hiddenSlotSelect.value = slot.value;
            });
            if (previousVal && previousVal === slot.value) {
              btn.classList.add("selected");
              hiddenSlotSelect.value = slot.value;
            }
          }
          slotGrid.appendChild(btn);
        });

        // Auto-select first open slot if none previously chosen
        if (!hiddenSlotSelect.value && hiddenSlotSelect.options.length > 0) {
          hiddenSlotSelect.selectedIndex = 0;
          const firstBtn = slotGrid.querySelector(".slot-btn:not(:disabled)");
          if (firstBtn) firstBtn.classList.add("selected");
        }

        slotStatus.textContent =
          selectableCount > 0
            ? `${selectableCount} open slot${selectableCount === 1 ? "" : "s"} available. Booked slots are locked automatically.`
            : "All slots for this date are already booked or passed. Please choose another date.";
      } catch (err) {
        slotStatus.textContent = "Unable to load slots right now. Please try again.";
      }
    };

    const loadDoctors = async (keepSelected = false) => {
      const deptId = deptSelect.value;
      const currentVal = docSelect.value;
      try {
        const res = await fetch(`/appointments/api/doctors?department_id=${encodeURIComponent(deptId)}`);
        const doctors = await res.json();
        docSelect.innerHTML = "";
        if (doctors.length === 0) {
          const opt = document.createElement("option");
          opt.value = "";
          opt.textContent = "No active doctors in this department";
          docSelect.appendChild(opt);
          updateDoctorSummary([]);
          loadSlots();
          return;
        }
        doctors.forEach((d) => {
          const opt = document.createElement("option");
          opt.value = d.id;
          opt.textContent = `${d.name} — ${d.specialization} (${currency}${Number(d.fee).toFixed(0)})`;
          docSelect.appendChild(opt);
        });
        if (keepSelected && currentVal && doctors.some((d) => String(d.id) === String(currentVal))) {
          docSelect.value = currentVal;
        }
        updateDoctorSummary(doctors);
        loadSlots();
      } catch (err) {
        slotStatus.textContent = "Failed to load doctors list.";
      }
    };

    deptSelect.addEventListener("change", () => loadDoctors(false));
    docSelect.addEventListener("change", () => {
      fetch(`/appointments/api/doctors?department_id=${encodeURIComponent(deptSelect.value)}`)
        .then((r) => r.json())
        .then((docs) => updateDoctorSummary(docs))
        .catch(() => {});
      loadSlots();
    });
    dateInput.addEventListener("change", loadSlots);

    loadDoctors(true);
  }

  // Dynamic Prescription Medicine Rows
  const addMedBtn = document.getElementById("addMedicineRow");
  const medContainer = document.getElementById("medicineRows");
  if (addMedBtn && medContainer) {
    const bindRemove = (row) => {
      const rm = row.querySelector(".remove-row-btn");
      if (rm) {
        rm.addEventListener("click", () => {
          if (medContainer.querySelectorAll(".med-row").length > 1) {
            row.remove();
          }
        });
      }
    };
    medContainer.querySelectorAll(".med-row").forEach(bindRemove);
    addMedBtn.addEventListener("click", () => {
      const tpl = document.getElementById("medicineRowTemplate");
      const clone = tpl.content.firstElementChild.cloneNode(true);
      bindRemove(clone);
      medContainer.appendChild(clone);
    });
  }

  // Dynamic Invoice Line Items + Live Calculation
  const invContainer = document.getElementById("invoiceRows");
  const addInvBtn = document.getElementById("addInvoiceRow");
  if (invContainer && addInvBtn) {
    const currency = invContainer.dataset.currency || "₹";
    const discountEl = document.getElementById("discount");
    const taxEl = document.getElementById("tax_rate");

    const recalc = () => {
      let subtotal = 0;
      invContainer.querySelectorAll(".inv-row").forEach((row) => {
        const qty = Math.max(1, parseFloat(row.querySelector(".inv-qty").value || "1"));
        const price = Math.max(0, parseFloat(row.querySelector(".inv-price").value || "0"));
        const line = qty * price;
        subtotal += line;
        row.querySelector(".inv-line-total").textContent = `${currency}${line.toFixed(2)}`;
      });
      const discount = Math.min(subtotal, Math.max(0, parseFloat((discountEl && discountEl.value) || "0")));
      const taxRate = Math.max(0, parseFloat((taxEl && taxEl.value) || "0"));
      const taxable = subtotal - discount;
      const taxAmt = (taxable * taxRate) / 100;
      const total = taxable + taxAmt;

      document.getElementById("calcSubtotal").textContent = `${currency}${subtotal.toFixed(2)}`;
      document.getElementById("calcDiscount").textContent = `-${currency}${discount.toFixed(2)}`;
      document.getElementById("calcTax").textContent = `${currency}${taxAmt.toFixed(2)}`;
      document.getElementById("calcTotal").textContent = `${currency}${total.toFixed(2)}`;
    };

    const bindRow = (row) => {
      row.querySelectorAll(".inv-qty, .inv-price").forEach((inp) => inp.addEventListener("input", recalc));
      const rm = row.querySelector(".remove-row-btn");
      if (rm) {
        rm.addEventListener("click", () => {
          if (invContainer.querySelectorAll(".inv-row").length > 1) {
            row.remove();
            recalc();
          }
        });
      }
    };

    invContainer.querySelectorAll(".inv-row").forEach(bindRow);
    addInvBtn.addEventListener("click", () => {
      const tpl = document.getElementById("invoiceRowTemplate");
      const clone = tpl.content.firstElementChild.cloneNode(true);
      bindRow(clone);
      invContainer.appendChild(clone);
      recalc();
    });
    if (discountEl) discountEl.addEventListener("input", recalc);
    if (taxEl) taxEl.addEventListener("input", recalc);
    recalc();
  }
});

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text == null ? "" : String(text);
  return div.innerHTML;
}
