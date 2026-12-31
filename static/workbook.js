/* Workbook navigation stays local. Only the selected indices go to the server. */
window.initWorkbook = function () {
  const review = document.querySelector('[data-review]');
  if (review && review.querySelector('[data-award]')) {
    const input = review.elements.score;
    const update = () => {
      const pct = 100 * input.valueAsNumber / Number(input.max);
      review.querySelector('[data-award]').textContent = input.validity.valid ?
        pct.toFixed(1) + '% · ' + Math.round(pct) + ' XP on publication' : '';
    };
    input.oninput = update;
    update();
  }
  const root = document.querySelector('[data-workbook]');
  if (!root || root.dataset.ready) return;
  root.dataset.ready = '1';
  const find = name => root.querySelector('[data-' + name + ']');
  const paper = root.querySelector('iframe'), sheet = find('sheet');
  const rows = Array.from(root.querySelectorAll('.wb-item'));
  const groups = [], files = new Map(), buttons = [];
  let index = 0, version = 0, saving = false, timer;
  const preview = root.dataset.mode === 'preview';
  if (!rows.length) return;
  rows.forEach((row, i) => {
    const d = row.dataset, key = d.year + '/' + d.book + '/' + d.page;
    if (groups.at(-1)?.key !== key) groups.push({ key, d, first: i, rows: [] });
    const group = groups.length - 1;
    groups[group].rows.push(row);
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = i + 1;
    b.onclick = () => {
      show(group);
      row.scrollIntoView({block: 'nearest'});
      row.querySelector('input:checked, input').focus({preventScroll:true});
    };
    root.querySelector('.wb-grid').append(b);
    buttons.push(b);
  });
  groups.forEach(({first, rows, d}, i) => {
    const span = rows.length === 1 ? first + 1 : (first + 1) + '–' + (first + rows.length);
    find('jump').add(new Option('Q' + span + '  ·  ' + d.year + '  /  PDF p. ' + d.page, i));
  });
  function refresh() {
    let count = 0;
    rows.forEach((row, i) => {
      const answered = !!row.querySelector(':checked');
      if (answered) count++;
      buttons[i].classList.toggle('answered', answered);
      buttons[i].classList.toggle('current', !row.hidden);
      buttons[i].setAttribute('aria-label', 'Question ' + (i+1) + (answered ? ', answered' : ', blank'));
    });
    root.querySelector('progress').value = count;
    find('count').textContent = count + ' / ' + rows.length + ' answered';
    const submit = sheet.querySelector('[data-submit-confirm]');
    if (submit) submit.dataset.submitConfirm = count === rows.length ? 'Submit all answers for review?' :
      (rows.length-count) + ' unanswered. Submit anyway?';
  }
  function show(n) {
    index = n;
    const {d, rows: current} = groups[n];
    rows.forEach(row => row.hidden = !current.includes(row));
    find('jump').value = n;
    find('prev').disabled = n === 0;
    find('next').disabled = n === groups.length - 1;
    find('direction').textContent = d.task;
    find('original').textContent = d.year + ' · p. ' + d.page + ' · #' + current.map(row => row.dataset.number).join(', ');
    const url = 'https://www.jlpt.jp/samples/sample' + d.year + '/pdf/' + d.book + '.pdf';
    const target = (files.get(d.year) || url) + '#page=' + d.page + '&view=FitH';
    find('link').href = url + '#page=' + d.page;
    if (paper.src !== target) paper.src = target;
    find('file-label').textContent = d.year + ' · ' + d.book + '.pdf';
    find('local').value = '';
    refresh();
  }
  find('jump').onchange = e => show(Number(e.target.value));
  find('prev').onclick = () => show(index-1);
  find('next').onclick = () => show(index+1);
  find('local').onchange = e => {
    const file = e.target.files[0], year = groups[index].d.year;
    if (!file || file.type !== 'application/pdf') return;
    if (files.has(year)) URL.revokeObjectURL(files.get(year));
    files.set(year,URL.createObjectURL(file));
    show(index);
  };
  async function save() {
    if (saving || !sheet.isConnected) return;
    saving = true;
    const sent = version;
    const body = new FormData(sheet);
    body.set('action','autosave');
    try {
      const result = await fetch(location.href, {method:'POST',body,credentials:'same-origin'});
      if (result.status !== 204) throw Error();
      find('status').textContent = 'Saved';
    } catch {
      find('status').textContent = 'Not saved. Choose again or submit to retry.';
    } finally {
      saving = false;
      if (sent !== version) save();
    }
  }
  sheet.addEventListener('change', e => {
    if (!e.target.matches('input[type=radio]')) return;
    refresh();
    if (preview) return;
    version++;
    find('status').textContent = 'Saving…';
    clearTimeout(timer);
    timer = setTimeout(save,180);
  });
  show(0);
  if (!preview) {
    const firstBlank = groups.findIndex(g => g.rows.some(r => !r.querySelector(':checked')));
    if (firstBlank > 0) show(firstBlank);
  }
};
window.initWorkbook();
