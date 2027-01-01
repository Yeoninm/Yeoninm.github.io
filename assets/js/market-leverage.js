(function () {
  'use strict';
  const byId = id => document.getElementById(id);
  const data = JSON.parse(byId('history-data').textContent);
  const day = byId('day');
  const chart = byId('chart');
  const buttons = document.querySelectorAll('#plot [data-span]');
  const stats = document.querySelectorAll('#stats b');
  const last = data.length - 1;
  const format = new Intl.NumberFormat('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  const value = n => format.format(n);
  const signed = n => (n > 0 ? '+' : '') + value(n);
  const date = i => data[i][0].replaceAll('-', '.');
  const x = offset => 64 + 600 * offset / (last - start);
  let start;

  function showDay() {
    const i = Number(day.value);
    const [, index, financing, margin] = data[i];
    byId('date').textContent = date(i);
    stats.forEach((el, j) => { el.textContent = value(data[i][j + 1]); });
    byId('mark').setAttribute('transform', 'translate(' + x(i - start) + ' 0)');
    if (i < 5) {
      byId('phase').textContent = '累计满五个交易日后可对照价融变化。';
    } else {
      const change = 100 * (index / data[i - 5][1] - 1);
      const delta = financing - data[i - 5][2];
      byId('phase').textContent = '近 5 日　指数 ' + signed(change) + '%　融资 ' + signed(delta) + ' 亿元';
    }
    day.setAttribute('aria-valuetext', date(i) + '，上证 ' + value(index) + '，融资 ' + value(financing) + ' 亿元，两融 ' + value(margin) + ' 亿元。');
  }

  function plot() {
    const rows = data.slice(start);
    const series = [1, 2, 3].map(k => rows.map(row => 100 * (row[k] / rows[0][k] - 1)));
    const values = series.flat();
    let low = Math.min(...values);
    let high = Math.max(...values);
    const step = [.1, .2, .5, 1, 2, 5, 10, 20, 25, 40, 50, 100].find(n => n >= (high - low) / 5) || 100;
    low = Math.floor(low / step) * step;
    high = Math.ceil(high / step) * step;
    const y = v => 226 - 208 * (v - low) / (high - low || 1);
    const fontSize = chart.clientWidth < 510 ? 22 : 14;
    const colors = ['accent', 'teal', 'warm'];
    chart.replaceChildren();
    function draw(tag, attrs) {
      const el = document.createElementNS('http://www.w3.org/2000/svg', tag);
      Object.entries(attrs).forEach(([key, val]) => el.setAttribute(key, val));
      chart.appendChild(el);
      return el;
    }
    for (let v = low; v <= high + .001; v += step) {
      draw('line', { x1: 64, x2: 664, y1: y(v), y2: y(v), stroke: 'var(--line)', 'stroke-width': Math.abs(v) < .001 ? 2 : 1 });
      draw('text', { x: 54, y: y(v) + 5, 'text-anchor': 'end', fill: 'var(--muted)', 'font-size': fontSize }).textContent = Number(v.toFixed(1)) + '%';
    }
    series.forEach((line, i) => {
      draw('polyline', {
        points: line.map((v, j) => x(j) + ',' + y(v)).join(' '),
        fill: 'none', stroke: 'var(--' + colors[i] + ')', 'stroke-width': i === 2 ? 1.7 : 2,
        'stroke-linejoin': 'round', 'stroke-dasharray': i === 2 ? '4 4' : 'none',
        'vector-effect': 'non-scaling-stroke'
      });
    });
    draw('line', { id: 'mark', x1: 0, x2: 0, y1: 11, y2: 234, stroke: 'var(--muted)', 'stroke-width': 1.25, 'stroke-dasharray': '3 3' });
    showDay();
  }

  function setRange(button) {
    start = Math.max(0, data.length - Number(button.dataset.span));
    day.min = start;
    day.value = last;
    byId('start').textContent = date(start);
    buttons.forEach(b => b.setAttribute('aria-pressed', String(b === button)));
    plot();
  }

  function scrub(event) {
    const rect = chart.getBoundingClientRect();
    const fraction = ((event.clientX - rect.left) / rect.width * 680 - 64) / 600;
    day.value = Math.round(start + Math.max(0, Math.min(1, fraction)) * (last - start));
    showDay();
  }

  buttons.forEach(b => b.addEventListener('click', () => setRange(b)));
  day.addEventListener('input', showDay);
  chart.addEventListener('pointerdown', scrub);
  chart.addEventListener('pointermove', e => {
    if (e.buttons === 1 || e.pointerType === 'mouse') scrub(e);
  });
  window.addEventListener('resize', plot);
  setRange(document.querySelector('#plot [aria-pressed="true"]'));
})();
