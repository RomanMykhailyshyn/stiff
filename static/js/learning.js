// Suffixes of the edited takes. Each object lists only the recorded designs.
(() => {
  const objects = {
    Banana: { Sectional: [1, 2, 3], Classic: [1, 2, 3], Rigid: [1, 2, 'fail_1'] },
    Box: { Sectional: [1, 2, 3], Classic: [1, 2, 3], Rigid: [1, 'fail_1', 'fail_2'] },
    Can: { Sectional: [1, 2, 3], Classic: [1, 2, 3, 4], Rigid: [1, 2, 'release_problem_1'] },
    Orange: { Sectional: [1, 2, 3], Classic: [1, 2, 3, 4, 5, 'fail_1', 'fail_2'] },
    Pear: { Sectional: [1, 2, 3], Classic: [1, 2, 3, 'fail_1'], Rigid: [1, 2, 'fail_1'] },
    'Real banana': { Rigid: [1] }
  };
  const designs = { Sectional: 'STIFF', Classic: 'Classic Fin-Ray', Rigid: 'Rigid' };

  // Frame indices are zero-based in the edited clips, recorded at 30000/1001 fps unless fps is given.
  const sequences = {
    Rigid_banana_fail_1: {
      title: 'The banana catches on the basket rim',
      frames: [[207, 'Banana approaches rim'], [243, 'Basket shifts back'],
               [300, 'Banana falls'], [345, 'Banana lands outside']],
      reason: 'The gripper lifts the banana at an angle, leaving one end below the rim. As the arm moves forward, the banana pushes the basket away from the white marks on the table. When the fingers open, the banana is still outside the basket.'
    },
    Rigid_box_fail_1: {
      title: 'The box tips onto its edge',
      frames: [[78, 'Gripper approaches'], [147, 'Contact near corner'],
               [216, 'Box tips onto edge'], [261, 'Box settles upright']],
      reason: 'The fingers close near an upper corner of the box. This off-center contact appears to turn the box around its lower edge. The fingers lose contact as the gripper rises, and the box rocks back onto its base.'
    },
    Rigid_box_fail_2: {
      title: 'The box spins out of the grasp',
      frames: [[138, 'Fingers close'], [216, 'Contact shifts left'],
               [228, 'Box spins away'], [270, 'Gripper lifts empty']],
      reason: 'The contact shifts toward the left edge of the box as the fingers close. The box rotates and slides toward the robot base, exposing the white cross. By the time the arm lifts, the box is outside the grasp.'
    },
    Rigid_pear_fail_1: {
      title: 'The pear rolls away from the fingers',
      frames: [[93, 'Gripper approaches'], [144, 'Fingers close'],
               [204, 'Pear rolls sideways'], [249, 'Gripper lifts empty']],
      reason: 'The pear turns as the rigid fingers close on its curved surface. The contact appears to push the pear sideways, away from the white cross. The gripper rises without securing the pear.'
    },
    Classic_orange_fail_1: {
      title: 'The orange slips during the lift',
      frames: [[114, 'Fingers close'], [144, 'Lift begins'],
               [156, 'Orange slips free'], [258, 'Orange stops outside']],
      reason: 'The orange moves with the fingers at first. As the gripper rises, the fingertips appear to slide along the curved surface until the orange slips free. It rolls to a stop at the front corner of the basket.'
    },
    Classic_orange_fail_2: {
      title: 'The second grasp misses the displaced orange',
      frames: [[114, 'Fingers close'], [150, 'Orange rolls right'],
               [204, 'Gripper tries again'], [252, 'Orange stays outside']],
      reason: 'The first grasp pushes the orange away from the white cross. The gripper descends again near the original position, but the orange has rolled toward the basket. The fingers close behind it and lift empty.'
    },
    Classic_pear_fail_1: {
      fps: 30,
      title: 'Two grasps catch only the edge of the pear',
      frames: [[72, 'Fingers close'], [90, 'Gripper lifts empty'],
               [148, 'Second grasp slips'], [230, 'Basket is dragged']],
      reason: 'The fingers close on the side of the pear and turn it, and the gripper rises without it. The second grasp again reaches only the edge and pushes the pear off the white cross. The arm continues to the basket without the pear, and the fingers drag the basket off its marks on the way back.'
    },
    Rigid_can_release_problem_1: {
      title: 'The can tips during release',
      frames: [[300, 'Can enters basket'], [324, 'Gripper lowers can'],
               [342, 'Can tilts sideways'], [375, 'Can rests on its side']],
      reason: 'The can enters the basket upright and starts to tilt while the fingers are still close to its side. Contact during withdrawal may have tipped it. The can stays inside the basket and settles on its side.'
    }
  };
  const player = document.getElementById('trial-player');
  const label = document.getElementById('trial-label');
  const speed = document.getElementById('trial-speed');
  const error = document.getElementById('trial-error');
  const chooser = document.querySelector('#video .trial-objects');
  const list = document.querySelector('#video .trial-list');
  const analysis = document.getElementById('trial-analysis');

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

  function loadTrial({btn, clip, description}) {
    const src = './static/videos/learning/edited/' + clip + '.mp4?v=silent';
    select(list, btn);
    label.textContent = description;
    error.hidden = true;
    error.querySelector('a').href = src;
    if (player.getAttribute('src') !== src) {
      player.removeAttribute('poster');
      player.src = src;
    }
  }

  function showSequence(trial) {
    analysis.hidden = !trial;
    if (!trial) return;
    const {title, frames, reason, fps = 30000 / 1001} = sequences[trial.clip];
    analysis.querySelector('.analysis-trial').textContent = trial.description;
    analysis.querySelector('h5').textContent = title;
    analysis.querySelector('.trial-explanation').textContent = reason;
    const strip = analysis.querySelector('.trial-frames');
    strip.replaceChildren();
    for (const [index, caption] of frames) {
      const seconds = index / fps;
      const item = document.createElement('li');
      const frame = document.createElement('button');
      frame.type = 'button';
      frame.setAttribute('aria-controls', player.id);
      const image = document.createElement('img');
      image.src = './static/images/stiff/learning/' + trial.clip + '-' + index + '.jpg';
      image.alt = '';
      image.width = image.height = 600;
      image.loading = 'lazy';
      const time = document.createElement('span');
      time.textContent = seconds.toFixed(1) + ' s';
      frame.append(image, time, caption);
      frame.addEventListener('click', () => {
        player.pause();
        player.preload = 'metadata';
        loadTrial(trial);
        // Seek inside the frame to avoid rounding to the preceding frame.
        player.currentTime = seconds + 0.5 / fps;
        player.scrollIntoView({block: 'nearest'});
      });
      item.append(frame);
      strip.append(item);
    }
  }

  function showObject(btn, object, initial = false) {
    select(chooser, btn);
    list.replaceChildren();
    const key = object.toLowerCase().replace(' ', '');
    // On a successful take, show the first documented issue for the same object.
    let example;
    for (const [design, takes] of Object.entries(objects[object])) {
      const group = document.createElement('fieldset');
      const legend = document.createElement('legend');
      legend.textContent = designs[design];
      group.append(legend);
      for (const take of takes) {
        const result = typeof take === 'number' ? 'Success ' + take :
          take.startsWith('fail_') ? 'Failure ' + take.split('_')[1] : 'Release issue';
        const clip = design + '_' + key + '_' + take;
        const description = [designs[design], object, result].join(' · ');
        const trial = {clip, description};
        if (!example && sequences[clip]) example = trial;
        trial.btn = button(result, () => {
          loadTrial(trial);
          showSequence(sequences[clip] ? trial : example);
          // A quick switch to another take interrupts the previous play request.
          player.play().catch(() => { if (player.error) error.hidden = false; });
        });
        group.append(trial.btn);
      }
      list.append(group);
    }
    const first = list.querySelector('button');
    if (initial) {
      select(list, first);
      showSequence(example);
    } else first.click();
  }

  // The label is true only while the viewer keeps the normal playback speed.
  player.addEventListener('ratechange', () => { speed.hidden = player.playbackRate !== 1; });
  player.addEventListener('error', () => { error.hidden = false; });
  for (const object of Object.keys(objects)) {
    chooser.append(button(object, btn => showObject(btn, object)));
  }
  showObject(chooser.firstElementChild, 'Banana', true);
})();
