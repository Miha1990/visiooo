(() => {
  'use strict';
  const section = document.querySelector('[data-progress-url]');
  if (!section) return;
  const running = () => [...section.querySelectorAll('[data-training-status]')]
    .some(row => ['queued', 'running'].includes(row.dataset.trainingStatus));
  async function poll() {
    if (!running()) return;
    if (!document.hidden) {
      try {
        const response = await fetch(section.dataset.progressUrl, {credentials: 'same-origin', cache: 'no-store'});
        if (response.redirected || [401, 403, 404].includes(response.status)) return;
        if (!response.ok) throw new Error('progress');
        const data = await response.json();
        for (const task of data.tasks) {
          const row = [...section.querySelectorAll('[data-training-id]')].find(item => item.dataset.trainingId === task.id);
          if (!row) continue;
          row.dataset.trainingStatus = task.status;
          const label = row.querySelector('[data-training-label]');
          const text = `${task.label} · ${task.cursor}/${task.total} частей · ${task.progress}% · Предложений: ${task.proposed}`;
          if (label.textContent !== text) label.textContent = text;
          row.querySelector('progress').value = task.progress;
          const error = row.querySelector('[data-training-error]');
          error.textContent = task.error;
          error.hidden = !task.error;
          const button = row.querySelector('button[name="operation"]');
          if (button && task.status === 'done') button.form.hidden = true;
          else if (button && ['failed', 'stopped'].includes(task.status)) {
            button.value = 'training_retry';
            button.textContent = 'Продолжить обработку';
            button.form.hidden = false;
          }
        }
      } catch (_) { /* A temporary network error must not discard an edited proposal. */ }
    }
    if (running()) setTimeout(poll, 5000);
  }
  if (running()) setTimeout(poll, 2000);
})();
