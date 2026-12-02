document.addEventListener('alpine:init', () => {
  Alpine.data('app', () => ({
    page: window.location.hash || '#home',
    message: '',
    user: null,
    busy: false,
    clubTab: 'overview',
    sports: ['Badminton', 'Tennis', 'Pickleball'],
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
