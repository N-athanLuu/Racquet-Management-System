document.addEventListener('alpine:init', () => {
  Alpine.data('app', () => ({
    page: window.location.hash || '#home',
    message: '',
    user: null,
    busy: false,
    clubTab: 'overview',
    selectedSport: 'Tennis',
    scheduleSport: 'Tennis',
    scheduleCourt: 1,
    firstCourtBySport: { Tennis: 1, Pickleball: 11, Badminton: 21 },
    scheduleHours: { opens: 8, closes: 20 },
    tabs: {
      overview: { label: 'AT A GLANCE', title: 'Overview', description: 'Your community, your matches, and your next game—all in one place.' },
      leaderboard: { label: 'THE STANDINGS', title: 'Leaderboard', description: 'Follow your community’s progress, one match at a time.' },
      schedules: { label: 'ON THE CALENDAR', title: 'Schedules', description: 'See what’s coming up on the court.' },
    },

    init() {
      fetch('/api/session').then(async (response) => {
        if (response.ok) this.user = (await response.json()).user
      }).catch(() => {})
    },

    get signup() { return this.page === '#signup' },
    get accountPage() { return !this.user && (this.signup || this.page === '#login') },

    courtsFor(sport) {
      const firstCourt = this.firstCourtBySport[sport]
      return Array.from({ length: 10 }, (_, index) => firstCourt + index)
    },

    get overviewCourts() { return this.courtsFor(this.selectedSport) },
    get scheduleCourts() { return this.courtsFor(this.scheduleSport) },

    scheduleCourtLabel(number) {
      return 'Court ' + number + ' · ' + (number % 2 === 0 ? 'Doubles' : 'Singles')
    },

    get scheduleSlots() {
      const { opens, closes } = this.scheduleHours
      return Array.from({ length: closes - opens }, (_, index) => {
        const start = opens + index
        return this.formatHour(start) + ' – ' + this.formatHour(start + 1)
      })
    },

    formatHour(hour) {
      return (hour % 12 || 12) + ':00 ' + (hour % 24 < 12 ? 'AM' : 'PM')
    },

    selectScheduleSport(sport) {
      this.scheduleSport = sport
      this.scheduleCourt = this.firstCourtBySport[sport]
    },

    scheduleMarkup: `
      <div class="schedule-pickers">
        <label class="sport-picker">
          Sports
          <select :value="scheduleSport" @change="selectScheduleSport($event.target.value)">
            <option>Tennis</option>
            <option>Pickleball</option>
            <option>Badminton</option>
          </select>
        </label>
        <label class="sport-picker">
          Court
          <select x-model.number="scheduleCourt">
            <template x-for="court in scheduleCourts" :key="court">
              <option :value="court" :selected="court === scheduleCourt" x-text="scheduleCourtLabel(court)"></option>
            </template>
          </select>
        </label>
      </div>
      <section aria-labelledby="court-schedule-heading">
        <h3 id="court-schedule-heading" x-text="scheduleSport + ' · ' + scheduleCourtLabel(scheduleCourt)"></h3>
        <ul class="court-schedule-slots">
          <template x-for="slot in scheduleSlots" :key="slot">
            <li>
              <span x-text="slot"></span>
              <button class="schedule-queue-button" type="button" disabled>Queue</button>
            </li>
          </template>
        </ul>
      </section>
    `,

    overviewMarkup: `
      <div class="club-overview">
        <label class="sport-picker">
          Sports
          <select x-model="selectedSport">
            <option>Tennis</option>
            <option>Pickleball</option>
            <option>Badminton</option>
          </select>
        </label>
        <div class="overview-courts" :data-sport="selectedSport">
          <template x-for="number in overviewCourts" :key="number">
            <section class="overview-court-card" :aria-labelledby="'court-title-' + number">
              <div class="overview-court-visual">
                <h3 :id="'court-title-' + number" x-text="'Court ' + number"></h3>
                <div class="overview-court-drawing" aria-hidden="true">
                  <div class="overview-court-singles"></div>
                  <div class="overview-court-service"></div>
                  <div class="overview-court-doubles-service"></div>
                  <div class="overview-court-net"></div>
                </div>
              </div>
              <dl class="overview-court-status">
                <dt>Status</dt>
                <dd></dd>
              </dl>
            </section>
          </template>
        </div>
      </div>
    `,

    navigate() {
      this.page = window.location.hash || '#home'
      this.message = ''
      this.$refs.accountForm?.reset()
      window.scrollTo({ top: 0, left: 0, behavior: 'instant' })
    },

    async submit(form) {
      const data = new FormData(form)
      const signup = this.signup
      if (signup && data.get('password') !== data.get('confirm')) {
        this.message = 'Your passwords do not match.'
        return
      }
      this.busy = true
      this.message = ''
      try {
        const response = await fetch(signup ? '/api/signup' : '/api/login', {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(Object.fromEntries(data)),
        })
        const result = await response.json()
        if (!response.ok) throw new Error(result.error || 'Unable to continue.')
        form.reset()
        if (signup) {
          this.page = '#login'
          window.history.replaceState(null, '', '#login')
          this.message = 'Account created. Please log in.'
        } else {
          this.user = result.user
          window.location.hash = '#home'
        }
      } catch (error) {
        this.message = error instanceof SyntaxError ? 'Account services are unavailable.' : error.message
      } finally { this.busy = false }
    },

    async logout() {
      this.busy = true
      try {
        const response = await fetch('/api/logout', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
        if (!response.ok) throw new Error('Unable to log out. Please try again.')
        this.user = null
        window.location.hash = '#home'
      } catch (error) { this.message = error.message }
      finally { this.busy = false }
    },
  }))
})
