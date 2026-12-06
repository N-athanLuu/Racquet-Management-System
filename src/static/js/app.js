document.addEventListener('alpine:init', () => {
  Alpine.data('app', () => ({
    page: window.location.hash || '#home',
    message: '',
    user: null,
    busy: false,
    polling: false,
    menuOpen: false,
    clubTab: 'overview',
    titles: {
      overview: 'Overview',
      calendar: 'Calendar',
      leaderboard: 'Leaderboard',
      sessions: 'Sessions & Queue',
      profile: 'Profile',
      player: 'Player',
      players: 'Players',
      settings: 'Settings',
    },
    sports: ['Tennis', 'Pickleball', 'Badminton'],
    days: ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
    rankNames: ['Bronze', 'Silver', 'Gold', 'Platinum', 'Diamond'],
    today: new Date().getDay(),

    sport: 'Tennis',
    courts: [],
    activeMatches: [],
    leaderboard: [],
    leaderSearch: '',
    leaderResults: [],
    leaderSort: 'elo',
    leaderOrder: 'desc',
    sessions: [],
    queues: {},
    schedule: [],
    viewed: null,
    eloHistory: [],

    players: [],
    playerSearch: '',
    playerSort: 'name',
    editing: null,
    confirmDelete: null,

    join: {},
    matchForm: {},
    newSession: { title: '', sport: 'Tennis', session_date: '', start_time: '18:00', end_time: '20:00', elo_bracket: 0 },
    settings: { name: '', student_id: '', class_year: '' },

    async init() {
      setInterval(async () => {
        if (this.busy || this.editing || this.polling || document.hidden) return
        this.polling = true
        await this.poll()
        this.polling = false
      }, 1000)
      try {
        this.user = (await this.api('GET', '/api/session')).user
      } catch {}
      let tab = localStorage.getItem('tab') || 'overview'
      if (!this.user && ['profile', 'settings', 'players'].includes(tab)) tab = 'overview'
      if (tab.startsWith('player:')) {
        await this.openPlayer(tab.slice(7))
        await this.refresh()
      } else {
        this.openTab(tab)
      }
    },

    async api(method, url, body) {
      const options = { method, headers: {} }
      if (body !== undefined) {
        options.headers['Content-Type'] = 'application/json'
        options.body = JSON.stringify(body)
      }
      const response = await fetch(url, options)
      const result = await response.json().catch(() => ({}))
      if (!response.ok) throw new Error(result.error || 'Something went wrong.')
      return result
    },

    async run(action) {
      this.busy = true
      this.message = ''
      try {
        await action()
        await this.refresh()
      } catch (error) {
        this.message = error.message
      } finally {
        this.busy = false
      }
    },

    async openTab(tab) {
      if (tab !== this.clubTab) this.message = ''
      this.clubTab = tab
      localStorage.setItem('tab', tab)
      this.menuOpen = false
      this.editing = null
      this.confirmDelete = null
      if (tab === 'settings' && this.user) {
        this.settings = { name: this.user.name, student_id: this.user.student_id, class_year: this.user.class_year ?? '' }
      }
      if (tab === 'profile' && this.user) await this.openPlayer(this.user.student_id, 'profile')
      await this.refresh()
    },

    async poll() {
      try {
        const [sessions, matches, leaderboard] = await Promise.all([
          this.api('GET', '/api/sessions'),
          this.api('GET', '/api/matches?active=true'),
          this.api('GET', '/api/leaderboard'),
        ])
        const active = sessions.sessions.filter((s) => s.is_active)
        const lists = await Promise.all(active.map((s) => this.api('GET', `/api/sessions/${s.session_id}/queue`)))
        const queues = {}
        active.forEach((s, i) => { queues[s.session_id] = lists[i].queue })
        for (const s of sessions.sessions) {
          if (!this.join[s.session_id]) this.join[s.session_id] = { format: 'singles', court_id: '', partner_id: '' }
        }
        this.activeMatches = matches.matches
        this.leaderboard = leaderboard.players
        this.queues = queues
        this.sessions = sessions.sessions
      } catch {}
    },

    async refresh() {
      try {
        const courts = (await this.api('GET', '/api/courts')).courts
        const sessions = (await this.api('GET', '/api/sessions')).sessions
        const queues = {}
        for (const s of sessions) {
          if (s.is_active) queues[s.session_id] = (await this.api('GET', `/api/sessions/${s.session_id}/queue`)).queue
          if (!this.join[s.session_id]) this.join[s.session_id] = { format: 'singles', court_id: '', partner_id: '' }
        }
        for (const c of courts) {
          if (!this.matchForm[c.court_id]) this.matchForm[c.court_id] = { format: 'singles', player1_id: '', player2_id: '', player3_id: '', player4_id: '' }
        }
        this.activeMatches = (await this.api('GET', '/api/matches?active=true')).matches
        this.leaderboard = (await this.api('GET', '/api/leaderboard')).players
        await this.searchLeaderboard()
        this.schedule = (await this.api('GET', '/api/schedule')).schedule
        this.courts = courts
        this.queues = queues
        this.sessions = sessions
        if (this.clubTab === 'players') await this.loadPlayers()
      } catch (error) {
        this.message = error.message
      }
    },

    async openPlayer(studentId, tab = 'player') {
      this.clubTab = tab
      if (tab === 'player') localStorage.setItem('tab', 'player:' + studentId)
      try {
        this.viewed = (await this.api('GET', `/api/players/${studentId}`)).player
        this.eloHistory = (await this.api('GET', `/api/players/${studentId}/elo`)).elo_history
      } catch (error) {
        this.message = error.message
      }
    },

    async searchLeaderboard() {
      const query = new URLSearchParams({ search: this.leaderSearch, sort: this.leaderSort, order: this.leaderOrder })
      try {
        this.leaderResults = (await this.api('GET', '/api/leaderboard?' + query)).players
      } catch (error) {
        this.message = error.message
      }
    },

    sortLeaderboard(column) {
      const same = (column === 'class_year') === (this.leaderSort === 'class_year')
      this.leaderOrder = same && this.leaderOrder === 'desc' ? 'asc' : 'desc'
      this.leaderSort = column
      this.searchLeaderboard()
    },
    sortArrow(column) { return this.leaderSort !== column ? '' : this.leaderOrder === 'asc' ? ' ▲' : ' ▼' },

    async loadPlayers() {
      const query = new URLSearchParams({ search: this.playerSearch, sort: this.playerSort })
      try {
        this.players = (await this.api('GET', '/api/players?' + query)).players
      } catch (error) {
        this.message = error.message
      }
    },
    sortPlayers(column) {
      this.playerSort = column
      this.loadPlayers()
    },
    savePlayer() {
      const { student_id, name, class_year, elo } = this.editing
      this.run(async () => {
        await this.api('PATCH', `/api/players/${student_id}`, { name, class_year, elo })
        this.editing = null
      })
    },
    deletePlayer(studentId) {
      if (this.confirmDelete !== studentId) { this.confirmDelete = studentId; return }
      this.confirmDelete = null
      this.run(() => this.api('DELETE', `/api/players/${studentId}`))
    },
    deleteSession(sessionId) {
      if (this.confirmDelete !== 'session-' + sessionId) { this.confirmDelete = 'session-' + sessionId; return }
      this.confirmDelete = null
      this.run(() => this.api('DELETE', `/api/sessions/${sessionId}`))
    },

    courtsFor(sport) { return this.courts.filter((c) => c.sport === sport) },
    matchOn(courtId) { return this.activeMatches.find((m) => m.court_id === courtId) },
    slotsOn(weekday, sport = null) { return this.schedule.filter((s) => s.weekday === weekday && (!sport || s.sport === sport)) },
    queueOf(sessionId) { return this.queues[sessionId] || [] },
    myEntry(sessionId) { return this.queueOf(sessionId).find((q) => q.student_id === this.user?.student_id) },
    addedOn(weekday, sport = null) { return this.sessions.filter((s) => s.schedule_id === null && (!sport || s.sport === sport) && new Date(s.session_date + 'T00:00').getDay() === weekday) },
    get top5() { return this.leaderboard.slice(0, 5) },
    get sessionDates() { return [...new Set(this.sessions.map((s) => s.session_date))] },
    sessionsOn(date) { return this.sessions.filter((s) => s.session_date === date) },
    formatDate(date) { return new Date(date + 'T00:00').toDateString() },
    formatTime(time) {
      const [hour, minute] = time.split(':').map(Number)
      return (hour % 12 || 12) + ':' + String(minute).padStart(2, '0') + (hour < 12 ? ' AM' : ' PM')
    },
    timeRange(item) { return this.formatTime(item.start_time) + ' – ' + this.formatTime(item.end_time) },

    playersOn(courtId) {
      const m = this.matchOn(courtId)
      if (!m) return []
      return [m.player1_name, m.player3_name, m.player2_name, m.player4_name].filter(Boolean)
    },
    waitingFor(courtId) {
      return Object.values(this.queues).flat().filter((q) => q.court_id === courtId).length
    },
    sideNames(m, side) {
      return side === 1 ? [m.player1_name, m.player3_name].filter(Boolean).join(' & ')
                        : [m.player2_name, m.player4_name].filter(Boolean).join(' & ')
    },

    joinQueue(sessionId) { this.run(() => this.api('POST', `/api/sessions/${sessionId}/queue`, this.join[sessionId])) },
    leaveQueue(sessionId, studentId = 'me') { this.run(() => this.api('DELETE', `/api/sessions/${sessionId}/queue/${studentId}`)) },
    assignCourt(sessionId, studentId, courtId) { this.run(() => this.api('PATCH', `/api/sessions/${sessionId}/queue/${studentId}`, { court_id: courtId })) },
    setActive(sessionId, isActive) { this.run(() => this.api('PATCH', `/api/sessions/${sessionId}`, { is_active: isActive })) },
    finishMatch(matchId, winnerId) { this.run(() => this.api('PATCH', `/api/matches/${matchId}`, { winner_id: winnerId })) },

    startMatch(sessionId, courtId) {
      const form = this.matchForm[courtId]
      const body = { session_id: sessionId, court_id: courtId, player1_id: form.player1_id, player2_id: form.player2_id }
      if (form.format === 'doubles') {
        body.player3_id = form.player3_id
        body.player4_id = form.player4_id
      }
      this.run(async () => {
        await this.api('POST', '/api/matches', body)
        this.matchForm[courtId] = { format: 'singles', player1_id: '', player2_id: '', player3_id: '', player4_id: '' }
      })
    },

    addSession() {
      const body = { ...this.newSession }
      if (!body.session_date) delete body.session_date
      this.run(async () => {
        await this.api('POST', '/api/sessions', body)
        this.newSession.title = ''
      })
    },

    saveSettings() {
      this.run(async () => {
        await this.api('PATCH', `/api/players/${this.user.student_id}`, this.settings)
        this.user = (await this.api('GET', '/api/session')).user
        this.message = 'Saved.'
      })
    },

    changePassword(form) {
      const data = Object.fromEntries(new FormData(form))
      this.run(async () => {
        await this.api('PATCH', '/api/players/me/password', data)
        form.reset()
        this.message = 'Password changed.'
      })
    },

    get signup() { return this.page === '#signup' },
    get accountPage() { return !this.user && (this.signup || this.page === '#login') },

    navigate() {
      this.page = window.location.hash || '#home'
      this.message = ''
      this.$refs.accountForm?.reset()
      window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
    },

    async submit(form) {
      const data = Object.fromEntries(new FormData(form))
      const signup = this.signup
      if (signup && data.password !== data.confirm) {
        this.message = 'Your passwords do not match.'
        return
      }
      this.busy = true
      this.message = ''
      try {
        const result = await this.api('POST', signup ? '/api/signup' : '/api/login', data)
        form.reset()
        if (signup) {
          this.page = '#login'
          window.history.replaceState(null, '', '#login')
          this.message = 'Account created. Please log in.'
        } else {
          this.user = result.user
          window.location.hash = '#home'
          this.openTab('overview')
        }
      } catch (error) {
        this.message = error.message
      } finally {
        this.busy = false
      }
    },

    async logout() {
      await this.run(() => this.api('POST', '/api/logout', {}))
      this.user = null
      this.viewed = null
      this.openTab('overview')
      window.location.hash = '#home'
    },
  }))
})
