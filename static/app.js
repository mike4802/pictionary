(() => {
  // --- Theme Toggle (Tokyo Night default / Light) ---
  const themeBtn = document.getElementById("btn-theme-toggle");
  const metaTheme = document.getElementById("meta-theme-color");

  function syncThemeUI() {
    const current = document.documentElement.getAttribute("data-theme") || "tokyo-night";
    if (themeBtn) {
      themeBtn.textContent = current === "tokyo-night" ? "☀️" : "🌙";
      themeBtn.title = current === "tokyo-night" ? "Switch to Light theme" : "Switch to Tokyo Night theme";
    }
    if (metaTheme) {
      metaTheme.setAttribute("content", current === "light" ? "#4f46e5" : "#16161e");
    }
  }

  syncThemeUI();

  if (themeBtn) {
    themeBtn.addEventListener("click", () => {
      const current = document.documentElement.getAttribute("data-theme") || "tokyo-night";
      const next = current === "tokyo-night" ? "light" : "tokyo-night";
      document.documentElement.setAttribute("data-theme", next);
      try {
        localStorage.setItem("pictionary-theme", next);
      } catch (e) {}
      syncThemeUI();
    });
  }

  async function postJSON(url, body = {}) {
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.status === 401) {
      window.location.href = "/login";
      return null;
    }
    return res.json();
  }

  // --- Word Card & Play State ---
  const wordCard = document.getElementById("word-card");
  const wordDisplay = document.getElementById("word-display");
  const wordHint = document.getElementById("word-hint");
  const wordBadge = document.getElementById("word-category-badge");
  const btnDraw = document.getElementById("btn-draw-word");
  const btnSkip = document.getElementById("btn-skip-word");
  const btnNextTeam = document.getElementById("btn-next-team");
  const currentTeamName = document.getElementById("current-team-name");
  const remainingLabel = document.getElementById("remaining-label");
  const resetUsedInline = document.getElementById("reset-used-inline");
  const categoryBar = document.getElementById("category-bar");

  let isRevealed = false;

  function applyBadgeClass(el, category) {
    if (!el) return;
    el.className = "badge";
    const lower = (category || "").toLowerCase();
    if (lower === "easy" || lower === "medium" || lower === "hard") {
      el.classList.add(`badge-${lower}`);
    }
  }

  function renderWordCard(wordObj, revealNow = false) {
    if (!wordCard) return;
    if (!wordObj) {
      wordCard.dataset.word = "";
      wordCard.dataset.category = "";
      wordCard.className = "word-card no-word";
      wordDisplay.textContent = "Ready to Draw?";
      wordHint.textContent = 'Tap "Draw Word" below to get a random word';
      wordBadge.hidden = true;
      if (btnSkip) btnSkip.disabled = true;
      isRevealed = false;
      return;
    }

    wordCard.dataset.word = wordObj.text;
    wordCard.dataset.category = wordObj.category;
    wordBadge.textContent = wordObj.category;
    applyBadgeClass(wordBadge, wordObj.category);
    wordBadge.hidden = false;
    if (btnSkip) btnSkip.disabled = false;

    isRevealed = revealNow;
    updateRevealView();
  }

  function updateRevealView() {
    if (!wordCard || !wordCard.dataset.word) return;
    if (isRevealed) {
      wordCard.className = "word-card has-word is-revealed";
      wordDisplay.textContent = wordCard.dataset.word;
      wordHint.textContent = "Tap card to hide again";
    } else {
      wordCard.className = "word-card has-word is-hidden";
      wordDisplay.textContent = "Tap to Reveal Word";
      wordHint.textContent = "Keep hidden while passing the phone";
    }
  }

  function updateGameUI(state, { revealWord = false, keepCurrentReveal = false } = {}) {
    if (!state) return;

    if (currentTeamName) {
      currentTeamName.textContent = state.current_team
        ? state.current_team.name
        : "No teams yet";
    }

    // Highlight active team row & update scores
    if (state.teams) {
      state.teams.forEach((team) => {
        const scoreEl = document.getElementById(`score-${team.id}`);
        if (scoreEl) scoreEl.textContent = team.score;
        const row = document.querySelector(`.score-row[data-team-id="${team.id}"]`);
        if (row) {
          const isCurrent = state.current_team && state.current_team.id === team.id;
          row.classList.toggle("is-current", Boolean(isCurrent));
        }
      });
    }

    // Update category pills and counts
    if (categoryBar) {
      const allCount = categoryBar.querySelector('[data-count-for="All"]');
      if (allCount && state.stats) allCount.textContent = state.stats.unused;
      if (state.categories) {
        state.categories.forEach((cat) => {
          const el = categoryBar.querySelector(`[data-count-for="${CSS.escape(cat.name)}"]`);
          if (el) el.textContent = cat.unused;
        });
      }
      categoryBar.querySelectorAll(".pill").forEach((pill) => {
        pill.classList.toggle("active", pill.dataset.category === state.selected_category);
      });
    }

    if (remainingLabel) {
      const rem = state.remaining_in_category ?? 0;
      const suffix = state.selected_category && state.selected_category !== "All"
        ? ` in ${state.selected_category}`
        : "";
      remainingLabel.textContent = `${rem} unused word${rem === 1 ? "" : "s"} left${suffix}`;
      if (resetUsedInline) {
        resetUsedInline.hidden = rem > 0;
      }
    }

    if (wordCard && !keepCurrentReveal) {
      renderWordCard(state.current_word, revealWord);
    }
  }

  // Initialize badge color on initial server render
  if (wordCard && wordCard.dataset.category) {
    applyBadgeClass(wordBadge, wordCard.dataset.category);
  }

  if (wordCard) {
    const toggleReveal = () => {
      if (!wordCard.dataset.word) return;
      isRevealed = !isRevealed;
      updateRevealView();
    };
    wordCard.addEventListener("click", toggleReveal);
    wordCard.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        toggleReveal();
      }
    });
  }

  async function handleDraw(revealImmediately) {
    if (!btnDraw) return;
    btnDraw.disabled = true;
    if (btnSkip) btnSkip.disabled = true;
    try {
      const data = await postJSON("/api/word/draw");
      if (!data) return;
      if (data.empty) {
        updateGameUI(data.state, { revealWord: false });
        if (wordDisplay && wordHint) {
          wordDisplay.textContent = "Out of Words!";
          wordHint.textContent = "Switch category or tap Reshuffle Words below";
        }
      } else {
        updateGameUI(data.state, { revealWord: revealImmediately });
      }
    } finally {
      btnDraw.disabled = false;
      if (btnSkip && wordCard && wordCard.dataset.word) {
        btnSkip.disabled = false;
      }
    }
  }

  if (btnDraw) {
    // Draw Word starts hidden so the phone can be handed safely to the drawer
    btnDraw.addEventListener("click", () => handleDraw(false));
  }

  if (btnSkip) {
    // Skip Word keeps the replacement word visible if the drawer was already looking at it
    btnSkip.addEventListener("click", () => handleDraw(isRevealed));
  }

  if (btnNextTeam) {
    btnNextTeam.addEventListener("click", async () => {
      const state = await postJSON("/api/turn/next");
      updateGameUI(state, { revealWord: false });
    });
  }

  if (categoryBar) {
    categoryBar.addEventListener("click", async (e) => {
      const pill = e.target.closest(".pill");
      if (!pill) return;
      const state = await postJSON("/api/category", {
        category: pill.dataset.category,
      });
      updateGameUI(state, { keepCurrentReveal: true });
    });
  }

  // Team selection by tapping a team name on the scoreboard
  document.addEventListener("click", async (e) => {
    const selectBtn = e.target.closest("[data-select-team]");
    if (selectBtn) {
      const teamId = Number(selectBtn.dataset.selectTeam);
      const state = await postJSON("/api/turn/select", { team_id: teamId });
      updateGameUI(state, { revealWord: false });
      return;
    }

    // Score + / - buttons
    const scoreBtn = e.target.closest(".btn-score");
    if (scoreBtn) {
      const teamId = Number(scoreBtn.dataset.teamId);
      const delta = Number(scoreBtn.dataset.delta);
      const data = await postJSON("/api/score", { team_id: teamId, delta });
      if (data && data.team) {
        const el = document.getElementById(`score-${data.team.id}`);
        if (el) el.textContent = data.team.score;
      }
    }
  });

  // Reset Scores button (on both Play and Teams pages)
  const btnResetScores = document.getElementById("btn-reset-scores");
  if (btnResetScores) {
    btnResetScores.addEventListener("click", async () => {
      if (!confirm("Reset all team scores to 0?")) return;
      const data = await postJSON("/api/scores/reset");
      if (data && data.teams) {
        data.teams.forEach((team) => {
          const el = document.getElementById(`score-${team.id}`);
          if (el) el.textContent = team.score;
        });
      }
    });
  }

  // New Game button (resets teams to Team 1 & Team 2, scores to 0, and reshuffles all words)
  const btnNewGame = document.getElementById("btn-new-game");
  if (btnNewGame) {
    btnNewGame.addEventListener("click", async () => {
      if (!confirm("Start a new game? This resets teams to Team 1 & Team 2, resets scores to 0, and makes all words available again.")) {
        return;
      }
      const state = await postJSON("/api/game/new");
      if (state) {
        window.location.reload();
      }
    });
  }
})();
