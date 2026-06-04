document.addEventListener('DOMContentLoaded', () => {
  document.querySelectorAll('.history-stat-card, .history-filter-bar, .history-service-card, .history-empty-state')
    .forEach((element, index) => {
      element.classList.add('history-reveal');
      element.style.animationDelay = `${Math.min(index * 70, 420)}ms`;
    });

  const filterForm = document.getElementById('filter-form');
  if (!filterForm) return;

  const searchInput = filterForm.querySelector('input[name="q"]');
  const autoSubmit = () => filterForm.requestSubmit ? filterForm.requestSubmit() : filterForm.submit();

  let searchTimer;
  if (searchInput) {
    searchInput.addEventListener('input', () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(autoSubmit, 280);
    });
  }

  filterForm.querySelectorAll('select').forEach((select) => {
    select.addEventListener('change', autoSubmit);
  });
});
