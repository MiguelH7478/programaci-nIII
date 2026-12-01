(() => {
  'use strict';

  document.addEventListener('DOMContentLoaded', () => {
    document.addEventListener('click', (event) => {
      const button = event.target.closest('.flash-close');
      if (button) button.closest('.flash')?.remove();
    });

    document.querySelectorAll('form[data-confirm]').forEach((form) => {
      form.addEventListener('submit', (event) => {
        if (!window.confirm(form.dataset.confirm || '¿Confirmas esta acción?')) event.preventDefault();
      });
    });

    document.querySelectorAll('[data-value]').forEach((bar) => {
      const value = Math.min(100, Math.max(0, Number(bar.dataset.value) || 0));
      bar.style.width = `${value}%`;
    });

    document.querySelectorAll('[data-print]').forEach((btn) => btn.addEventListener('click', () => window.print()));

    document.querySelectorAll('[data-copy-target]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const target = document.getElementById(btn.dataset.copyTarget || '');
        if (!target) return;
        const value = target.value || target.textContent || '';
        const feedback = document.getElementById('qr-copy-feedback');
        try {
          if (navigator.clipboard?.writeText) {
            await navigator.clipboard.writeText(value);
          } else {
            target.select?.();
            document.execCommand('copy');
          }
          btn.textContent = 'Enlace copiado';
          if (feedback) feedback.textContent = 'Enlace copiado al portapapeles.';
          setTimeout(() => { btn.textContent = 'Copiar enlace'; if (feedback) feedback.textContent = ''; }, 2200);
        } catch {
          if (feedback) feedback.textContent = 'No se pudo copiar automáticamente. Copia la URL manualmente.';
        }
      });
    });

    const form = document.querySelector('[data-appointment-form]');
    if (!form) return;
    const service = form.querySelector('[data-service-select]');
    const duration = form.querySelector('[data-duration-input]');
    const price = form.querySelector('[data-price-input]');
    let userChangedDuration = Boolean(duration?.value);
    let userChangedPrice = Boolean(price?.value);
    duration?.addEventListener('input', () => { userChangedDuration = true; });
    price?.addEventListener('input', () => { userChangedPrice = true; });
    service?.addEventListener('change', () => {
      const option = service.selectedOptions[0];
      if (!option || !option.value) return;
      if (duration && !userChangedDuration) duration.value = option.dataset.duration || '';
      if (price && !userChangedPrice) price.value = option.dataset.price || '';
    });
  });
})();
