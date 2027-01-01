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
  const sheet = find('sheet'), preview = root.dataset.mode === 'preview';
  const rows = Array.from(root.querySelectorAll('.wb-item'));
  let index = 0, version = 0, saving = false, advance, pendingSave;
  const answered = row => !!row.querySelector('input:checked');
  const buttons = rows.map((row, i) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = i + 1;
    b.onclick = () => {root.querySelector('.wb-map').open = false; show(i)};
    root.querySelector('.wb-grid').append(b);
    return b;
  });
  function refresh() {
    let count = 0;
    rows.forEach((row, i) => {
      const done = answered(row);
      if (done) count++;
      buttons[i].classList.toggle('answered', done);
      buttons[i].setAttribute('aria-current', i === index ? 'step' : 'false');
      buttons[i].setAttribute('aria-label', 'Question ' + (i+1) + (done ? ', answered' : ', blank'));
    });
    root.querySelector('progress').value = count;
    find('count').textContent = count + ' / ' + rows.length + ' answered';
    const last = index === rows.length - 1;
    find('next').hidden = last;
    find('finish').hidden = !last && count < rows.length;
    if (!preview) find('finish').dataset.submitConfirm = count === rows.length ?
      'Submit all answers for teacher review?' : (rows.length-count) + ' unanswered. Submit anyway?';
  }
  function show(i, initial = false) {
    clearTimeout(advance);
    rows[index].hidden = true;
    index = i;
    rows[index].hidden = false;
    find('prev').disabled = index === 0;
    find('current').textContent = 'Question ' + (index+1) + ' / ' + rows.length;
    refresh();
    if (!initial) {
      find('current').focus({preventScroll:true});
      if (root.getBoundingClientRect().top < 0) root.scrollIntoView({block:'start'});
    }
  }
  find('prev').onclick = () => show(index - 1);
  find('next').onclick = () => show(index + 1);
  if (preview) {
    find('key').onchange = e => {
      clearTimeout(advance);
      root.classList.toggle('show-answers', e.target.checked);
    };
    find('finish').onclick = () => {
      sheet.querySelectorAll('input[type=radio]').forEach(input => input.checked = false);
      show(0);
    };
  }
  async function save() {
    if (saving || !sheet.isConnected || sheet.dataset.native) return;
    saving = true;
    const sent = version;
    const body = new FormData(sheet);
    body.set('action','autosave');
    try {
      const result = await fetch(location.href,{method:'POST',body,credentials:'same-origin',keepalive:true});
      if (result.status !== 204) throw Error();
      if (sent === version) find('status').textContent = 'Saved';
    } catch {
      find('status').textContent = 'Not saved. Choose again or submit to retry.';
    } finally {
      saving = false;
      if (sent !== version) save();
    }
  }
  sheet.addEventListener('click', e => {
    if (!e.target.matches('input[type=radio]')) return;
    clearTimeout(advance);
    refresh();
    if (!preview) {
      version++;
      find('status').textContent = 'Saving…';
      clearTimeout(pendingSave);
      pendingSave = setTimeout(save,100);
    }
    if (index < rows.length - 1 && !find('key')?.checked) {
      advance = setTimeout(() => show(index+1),260);
    }
  });
  sheet.addEventListener('submit', () => clearTimeout(advance));
  const blank = rows.findIndex(row => !answered(row));
  show(blank < 0 ? rows.length - 1 : blank,true);
};
window.initWorkbook();
