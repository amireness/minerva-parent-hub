for (const explorer of document.querySelectorAll('[data-choices]')) {
  const controls = explorer.querySelector('[data-choice-buttons]');
  const choices = [...controls.querySelectorAll('[data-choice]')];
  const answers = explorer.querySelectorAll('[data-answer]');
  const arcs = explorer.querySelectorAll('[data-arc]');

  function select(key) {
    for (const choice of choices) choice.setAttribute('aria-pressed', String(choice.dataset.choice === key));
    for (const answer of answers) answer.hidden = answer.dataset.answer !== key;
    for (const arc of arcs) arc.classList.toggle('selected', arc.dataset.arc === key);
  }

  for (const choice of choices) choice.addEventListener('click', () => select(choice.dataset.choice));
  for (const arc of arcs) {
    arc.addEventListener('click', () => choices.find(choice => choice.dataset.choice === arc.dataset.arc).click());
  }
  controls.hidden = false;
  explorer.classList.add('choices-ready');
  select(choices[0].dataset.choice);
}
