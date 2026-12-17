// Lesson quick check: instant feedback per question; a finished check marks the lesson done in this browser.
(() => {
  const form = document.getElementById('quiz'); if (!form) return;
  const acct = document.getElementById('acct'); if (acct && window.RA) acct.innerHTML = RA.barHTML();
  const qs = [...form.querySelectorAll('.q')], score = document.getElementById('score');
  form.addEventListener('change', e => {
    const q = e.target.closest('.q'); if (!q || q.classList.contains('answered')) return;
    const right = e.target.value === q.dataset.a;
    q.classList.add('answered', right ? 'right' : 'wrong');
    q.querySelector('.why b').textContent = right ? 'Correct.' : 'Not quite.';
    q.querySelectorAll('input').forEach(i => { i.disabled = true; });
    q.querySelectorAll('label')[+q.dataset.a].style.borderColor = 'var(--gr)';
    if (!right) e.target.closest('label').style.borderColor = '#ff4d5e';
    const answered = qs.filter(x => x.classList.contains('answered')), ok = qs.filter(x => x.classList.contains('right')).length;
    if (answered.length === qs.length) {
      score.textContent = `> ${ok}/${qs.length} correct. ` + (ok === qs.length ? 'Nice work. You\'re ready for the missions.' : 'Review the answers above, then give the missions a try.');
      try {
        const L = JSON.parse(localStorage.getItem('lesson_done') || '{}');
        const prev = L[form.dataset.lesson];
        if (!prev || ok >= prev.score) L[form.dataset.lesson] = { score: ok, of: qs.length };
        localStorage.setItem('lesson_done', JSON.stringify(L));
      } catch (e) {}
    }
  });
})();
