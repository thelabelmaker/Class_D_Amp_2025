/* Leaderboard frontend — Class D Amp 2025 */
(function () {
  'use strict';

  const PER_PAGE = 20;

  let currentInterval = 'all';
  let currentPage     = 1;
  let totalPages      = 1;

  // DOM refs
  const tbody     = document.getElementById('leaderboard-body');
  const emptyMsg  = document.getElementById('empty-msg');
  const errorMsg  = document.getElementById('error-msg');
  const pageInfo  = document.getElementById('page-info');
  const btnPrev   = document.getElementById('btn-prev');
  const btnNext   = document.getElementById('btn-next');
  const tabs      = document.querySelectorAll('.interval-tabs .tab');

  // -------------------------------------------------------------------------
  // Fetch & render
  // -------------------------------------------------------------------------

  function showSkeleton() {
    tbody.innerHTML = Array.from({ length: 5 }, () =>
      '<tr class="skeleton"><td></td><td></td><td></td></tr>'
    ).join('');
    emptyMsg.classList.add('hidden');
    errorMsg.classList.add('hidden');
  }

  function rankLabel(rank) {
    const medals = { 1: '🥇', 2: '🥈', 3: '🥉' };
    return medals[rank] ?? String(rank);
  }

  function rankClass(rank) {
    if (rank === 1) return 'rank-1';
    if (rank === 2) return 'rank-2';
    if (rank === 3) return 'rank-3';
    return '';
  }

  function buildAvatar(entry) {
    if (entry.avatar_url) {
      return `<img class="avatar" src="${escHtml(entry.avatar_url)}"
                   alt="${escHtml(entry.username)}'s avatar"
                   onerror="this.replaceWith(initials('${escHtml(entry.username)}'))">`;
    }
    return `<div class="avatar-initials">${escHtml(initials(entry.username))}</div>`;
  }

  function initials(name) {
    return name
      .split(/\s+/)
      .slice(0, 2)
      .map(w => w[0] || '')
      .join('');
  }

  function escHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatScore(n) {
    return Number(n).toLocaleString();
  }

  function renderRows(entries) {
    if (entries.length === 0) {
      tbody.innerHTML = '';
      emptyMsg.classList.remove('hidden');
      return;
    }
    emptyMsg.classList.add('hidden');
    tbody.innerHTML = entries.map(e => `
      <tr>
        <td class="rank-cell ${rankClass(e.rank)}">${rankLabel(e.rank)}</td>
        <td>
          <div class="user-cell">
            ${buildAvatar(e)}
            <span class="username">${escHtml(e.username)}</span>
          </div>
        </td>
        <td class="score-cell">${formatScore(e.total_points)}</td>
      </tr>
    `).join('');
  }

  async function fetchLeaderboard() {
    showSkeleton();
    try {
      const url = `/api/leaderboard?interval=${currentInterval}&page=${currentPage}&per_page=${PER_PAGE}`;
      const res = await fetch(url);
      if (!res.ok) {
        const body = await res.json().catch(() => ({}));
        throw new Error(body.error || `HTTP ${res.status}`);
      }
      const data = await res.json();

      totalPages = data.total_pages || 1;
      renderRows(data.leaderboard || []);
      updatePagination(data.page, data.total_pages, data.total);
    } catch (err) {
      tbody.innerHTML = '';
      errorMsg.textContent = `Failed to load leaderboard: ${err.message}`;
      errorMsg.classList.remove('hidden');
      updatePagination(1, 1, 0);
    }
  }

  function updatePagination(page, pages, total) {
    btnPrev.disabled = page <= 1;
    btnNext.disabled = page >= pages;
    pageInfo.textContent = total > 0
      ? `Page ${page} of ${pages} (${total.toLocaleString()} users)`
      : '';
  }

  // -------------------------------------------------------------------------
  // Event listeners
  // -------------------------------------------------------------------------

  tabs.forEach(tab => {
    tab.addEventListener('click', () => {
      tabs.forEach(t => t.classList.remove('active'));
      tab.classList.add('active');
      currentInterval = tab.dataset.interval;
      currentPage = 1;
      fetchLeaderboard();
    });
  });

  btnPrev.addEventListener('click', () => {
    if (currentPage > 1) { currentPage--; fetchLeaderboard(); }
  });

  btnNext.addEventListener('click', () => {
    if (currentPage < totalPages) { currentPage++; fetchLeaderboard(); }
  });

  // -------------------------------------------------------------------------
  // Initial load
  // -------------------------------------------------------------------------
  fetchLeaderboard();
})();
