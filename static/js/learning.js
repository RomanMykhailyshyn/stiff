// Suffixes of the edited takes. Each object lists only the recorded designs.
(() => {
  const objects = {
    Banana: { Sectional: [1, 2, 3], Classic: [1, 2, 3], Rigid: [1, 2, 'fail_1'] },
    Box: { Sectional: [1, 2, 3], Classic: [1, 2, 3], Rigid: [1, 'fail_1', 'fail_2'] },
    Can: { Sectional: [1, 2, 3], Classic: [1, 2, 3, 4], Rigid: [1, 2, 'release_problem_1'] },
    Orange: { Sectional: [1, 2, 3], Classic: [1, 2, 3, 4, 5, 'fail_1', 'fail_2'] },
    Pear: { Sectional: [1, 2, 3], Classic: [1, 2, 3], Rigid: [1, 2, 'fail_1'] },
    'Real banana': { Rigid: [1] }
  };
  const designs = { Sectional: 'STIFF', Classic: 'Classic Fin-Ray', Rigid: 'Rigid' };
  const player = document.getElementById('trial-player');
  const label = document.getElementById('trial-label');
  const error = document.getElementById('trial-error');
  const chooser = document.querySelector('#video .trial-objects');
  const list = document.querySelector('#video .trial-list');

  function button(text, onClick) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = text;
    btn.setAttribute('aria-pressed', 'false');
    btn.addEventListener('click', () => onClick(btn));
    return btn;
  }

  function select(container, btn) {
    container.querySelector('[aria-pressed="true"]')?.setAttribute('aria-pressed', 'false');
    btn.setAttribute('aria-pressed', 'true');
  }

  function play(btn, src, description) {
    select(list, btn);
    label.textContent = description;
    error.hidden = true;
    error.querySelector('a').href = src;
    if (player.getAttribute('src') !== src) {
      player.removeAttribute('poster');
      player.src = src;
    }
    // A quick switch to another take interrupts the previous play request.
    player.play().catch(() => { if (player.error) error.hidden = false; });
  }

  function showObject(btn, object, initial = false) {
    select(chooser, btn);
    list.replaceChildren();
    const key = object.toLowerCase().replace(' ', '');
    for (const [design, takes] of Object.entries(objects[object])) {
      const group = document.createElement('fieldset');
      const legend = document.createElement('legend');
      legend.textContent = designs[design];
      group.append(legend);
      for (const take of takes) {
        const result = typeof take === 'number' ? 'Success ' + take :
          take.startsWith('fail_') ? 'Failure ' + take.split('_')[1] : 'Release issue';
        const src = './static/videos/learning/edited/' + design + '_' + key + '_' + take + '.mp4?v=silent';
        const description = [designs[design], object, result].join(' · ');
        group.append(button(result, b => play(b, src, description)));
      }
      list.append(group);
    }
    const first = list.querySelector('button');
    if (initial) select(list, first);
    else first.click();
  }

  player.addEventListener('error', () => { error.hidden = false; });
  for (const object of Object.keys(objects)) {
    chooser.append(button(object, btn => showObject(btn, object)));
  }
  showObject(chooser.firstElementChild, 'Banana', true);
})();
