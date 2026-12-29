'use strict';
// Один и тот же отступ в четыре модуля для экранного и печатного кода.
window.trmkQR = matrix => {
  const size = matrix.length + 8;
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 '+size+' '+size);
  svg.setAttribute('shape-rendering','crispEdges');
  svg.setAttribute('aria-label','QR-код позиции');
  svg.setAttribute('role','img');
  const path = document.createElementNS(svg.namespaceURI,'path');
  let d = '';
  matrix.forEach((line,y) => {
    for (const run of line.matchAll(/1+/g)) {
      d += 'M'+(run.index+4)+' '+(y+4)+'h'+run[0].length+'v1h-'+run[0].length+'z';
    }
  });
  path.setAttribute('d',d);
  path.setAttribute('fill','#000');
  svg.append(path);
  return svg;
};

window.trmkLabel = async ({title, name, meta, url, payload}) => {
  if (document.getElementById('stockLabel')) return;
  const dialog = document.createElement('dialog');
  dialog.id = 'stockLabel';
  dialog.setAttribute('aria-labelledby','labelTitle');
  dialog.innerHTML = '<header><h2 id="labelTitle">QR-этикетка</h2><button class="btn" aria-label="Закрыть" type="button">×</button></header>' +
    '<p role="status"></p><section hidden><article><small></small><strong></strong><div></div><span></span></article>' +
    '<p></p>' +
    '<footer><a class="btn" target="_blank" rel="noopener">Открыть ссылку</a>' +
    '<button class="btn btn-primary" type="button">Печать</button></footer></section>';
  document.body.append(dialog);
  dialog.querySelector('header button').onclick = () => dialog.close();
  dialog.querySelector('footer button').onclick = () => window.print();
  const status = dialog.querySelector('[role=status]');
  const section = dialog.querySelector('section');
  dialog.onclose = () => dialog.remove();
  dialog.querySelector('section p').textContent = url.startsWith('/uchet/warehouse/')
    ? 'По коду откроется карточка. Для просмотра нужен доступ к этому складу.'
    : 'Отсканируйте этикетку камерой телефона, чтобы добавить позицию в корзину. Для просмотра карточки на сайте нужен доступ.';
  section.hidden = true;
  status.textContent = 'Готовим этикетку…';
  dialog.showModal();
  try {
    const response = await fetch(url, {
      method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload || {})
    });
    const result = await response.json();
    if (!dialog.open) return;
    if (!response.ok) throw Error(result.detail || 'Не удалось создать этикетку.');
    const link = new URL(result.url);
    if (link.origin !== location.origin) throw Error('Адрес этикетки не совпадает с адресом сайта.');
    section.querySelector('div').replaceChildren(window.trmkQR(result.matrix));
    section.querySelector('small').textContent = title;
    section.querySelector('strong').textContent = name;
    section.querySelector('span').textContent = meta;
    section.querySelector('a').href = link.href;
    section.hidden = false;
    status.textContent = '';
  } catch (error) {
    status.textContent = error.message || 'Проверьте соединение и повторите попытку.';
  }
};
