// Встраивается в начало таблицы. Одно правило на столбец вместо обхода всех ячеек.
(() => {
  const table = document.getElementById('stockTable');
  const tools = document.getElementById('stockTools');
  const key = tools.dataset.key + '_layout';
  const fields = [...tools.querySelectorAll('[data-field]')];
  const dense = document.getElementById('dense');
  let layout = {hidden:['location','minimum'], dense:true};
  try {
    const saved = JSON.parse(localStorage.getItem(key));
    if (Array.isArray(saved?.hidden)) layout = saved;
  } catch {}
  dense.checked = !!layout.dense;
  for (const field of fields) field.checked = !layout.hidden.includes(field.dataset.field);

  function apply() {
    table.classList.toggle('dense', dense.checked);
    const hidden = fields.filter(f => !f.checked).map(f => f.dataset.field);
    table.dataset.hide = hidden.join(' ');
    return hidden;
  }
  apply();
  document.getElementById('viewOptions').addEventListener('change', () => {
    const hidden = apply();
    try { localStorage.setItem(key, JSON.stringify({hidden,dense:dense.checked})); } catch {}
  });
})();
