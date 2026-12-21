// The complete dated list and all source links are available without JavaScript.
const form = document.querySelector('#filters');
const search = form.querySelector('#query');
const role = form.querySelector('#role');
const statusFilter = form.querySelector('#status');
const table = document.querySelector('#threads');
const counter = document.querySelector('#count');
const more = document.querySelector('#more');
const rows = [...table.tBodies[0].rows].map(row => ({
  row,
  text: [...row.querySelectorAll('th > a, th > span:not(.comments), td')]
    .map(el => el.textContent).join(' ').toLowerCase(),
}));
const initial = rows.filter(item => item.row.dataset.role === 'pr').length;

function update(expanded = false) {
  const terms = search.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const filtered = terms.length || role.value || statusFilter.value;
  let matches = 0;
  let shown = 0;
  for (const {row, text} of rows) {
    const match = (!role.value || row.dataset.role === role.value)
      && (!statusFilter.value || row.dataset.status === statusFilter.value)
      && terms.every(term => text.includes(term));
    if (match) matches++;
    row.hidden = !(match && (filtered || expanded || shown < initial));
    if (!row.hidden) shown++;
  }
  table.hidden = !shown;
  more.hidden = shown === matches;
  more.textContent = 'Show all ' + matches + ' discussions';
  counter.textContent = !shown ? 'No matches. Try another search or reset the filters.'
    : shown < matches ? 'Showing ' + shown + ' of ' + matches + ' discussions · Kovalev’s pull requests first'
    : matches + (matches === 1 ? ' discussion' : ' discussions');
}

form.addEventListener('submit', event => event.preventDefault());
form.addEventListener('input', () => update());
form.addEventListener('reset', () => {
  // The reset event precedes restoration of the form's default control values.
  requestAnimationFrame(() => {
    update();
    search.focus();
  });
});
more.addEventListener('click', () => {
  const next = table.querySelector('tr[hidden] a');
  update(true);
  next?.focus();
});
form.hidden = false;
update();
