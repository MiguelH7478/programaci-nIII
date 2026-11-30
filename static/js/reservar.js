(() => {
  'use strict';
  const form = document.getElementById('booking-form');
  if (!form) return;
  const service = document.getElementById('service_id');
  const date = document.getElementById('fecha');
  const barber = document.getElementById('barber_id');
  const slotsContainer = document.getElementById('slots-container');
  const status = document.getElementById('availability-status');
  const feedback = document.getElementById('slot-feedback');
  const startsAt = document.getElementById('starts_at');
  const submit = document.getElementById('submit-booking');
  const summary = document.getElementById('booking-summary');
  const url = form.dataset.availabilityUrl;

  let selectedSlot = null;
  let selectedBarberId = '';

  function resetSelection(message) {
    selectedSlot = null;
    selectedBarberId = '';
    startsAt.value = '';
    submit.disabled = true;
    summary.textContent = message || 'Aún no has seleccionado un horario.';
  }

  function setFeedback(message) {
    feedback.textContent = message || '';
    feedback.hidden = !message;
  }

  function renderSlots(payload) {
    slotsContainer.innerHTML = '';
    setFeedback('');
    resetSelection('Selecciona un horario disponible.');
    if (payload.closed) {
      status.textContent = 'La barbería está cerrada en la fecha seleccionada.';
      return;
    }
    status.textContent = `Horario: ${payload.business_hours.open} - ${payload.business_hours.close} · Duración ${payload.service.duration_min} min`;

    const groups = payload.barbers || [];
    if (!groups.length) {
      status.textContent = 'No hay barberos activos para esta selección.';
      return;
    }

    let anyAvailable = false;
    groups.forEach((b) => {
      const wrap = document.createElement('section');
      wrap.className = 'barber-slots';
      const head = document.createElement('div');
      head.className = 'barber-slots-head';
      head.innerHTML = `<div><strong>${b.name}</strong><small>${b.specialty || 'Barbero'}</small></div><span class="count-chip">${b.available_slots.length} disponibles</span>`;
      wrap.appendChild(head);

      const grid = document.createElement('div');
      grid.className = 'slots-grid';
      b.slots.forEach((slot) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `slot-btn ${slot.available ? 'is-available' : 'is-busy'}`;
        btn.textContent = slot.time;
        btn.disabled = !slot.available;
        if (slot.available) {
          anyAvailable = true;
          btn.addEventListener('click', () => {
            slotsContainer.querySelectorAll('.slot-btn.is-selected').forEach((el) => el.classList.remove('is-selected'));
            btn.classList.add('is-selected');
            selectedSlot = slot.iso;
            selectedBarberId = String(b.id);
            startsAt.value = slot.iso;
            if (!barber.value) barber.value = String(b.id);
            submit.disabled = false;
            summary.textContent = `${payload.service.name} con ${b.name} · ${date.value} ${slot.time}`;
            setFeedback('');
          });
        }
        grid.appendChild(btn);
      });
      wrap.appendChild(grid);

      if (!b.available_slots.length) {
        const msg = document.createElement('p');
        msg.className = 'slot-help';
        msg.textContent = b.next_available ? `No hay horarios libres en esta fecha. Próximo disponible: ${b.next_available}.` : 'No hay horarios disponibles en esta fecha.';
        wrap.appendChild(msg);
      } else if (b.next_available_after_requested) {
        const msg = document.createElement('p');
        msg.className = 'slot-help';
        msg.textContent = `Ese barbero ya está ocupado a la hora solicitada. Disponible desde ${b.next_available_after_requested}.`;
        wrap.appendChild(msg);
      }
      slotsContainer.appendChild(wrap);
    });

    if (!anyAvailable) {
      setFeedback('No hay horarios disponibles para la selección actual. Prueba otra fecha o barbero.');
    }
  }

  async function loadAvailability() {
    setFeedback('');
    if (!service.value || !date.value) {
      slotsContainer.innerHTML = '';
      status.textContent = 'Selecciona servicio y fecha para ver horarios.';
      resetSelection();
      return;
    }
    status.textContent = 'Consultando disponibilidad...';
    resetSelection('Consultando horarios...');
    const params = new URLSearchParams({ servicio_id: service.value, fecha: date.value });
    if (barber.value) params.set('barbero_id', barber.value);
    try {
      const res = await fetch(`${url}?${params.toString()}`, { headers: { 'Accept': 'application/json' } });
      const data = await res.json();
      if (!res.ok) throw new Error(data.error || 'No se pudo consultar disponibilidad.');
      renderSlots(data);
    } catch (err) {
      slotsContainer.innerHTML = '';
      status.textContent = 'No se pudo cargar la disponibilidad.';
      setFeedback(err.message || 'Error de disponibilidad.');
      resetSelection();
    }
  }

  service.addEventListener('change', loadAvailability);
  date.addEventListener('change', loadAvailability);
  barber.addEventListener('change', () => { resetSelection(); loadAvailability(); });

  form.addEventListener('submit', (e) => {
    if (!startsAt.value) {
      e.preventDefault();
      setFeedback('Selecciona un horario disponible antes de confirmar.');
    }
  });

  document.querySelectorAll('[data-print]').forEach((btn) => btn.addEventListener('click', () => window.print()));
})();
