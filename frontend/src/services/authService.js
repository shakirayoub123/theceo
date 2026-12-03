// src/services/authService.js

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || '/api'

// Endpoints where a 401 is a real answer (bad password, expired session), not
// a stale access cookie to renew.
const NO_REFRESH_PATHS = [
  '/auth/login',
  '/auth/register',
  '/auth/refresh',
  '/auth/logout',
  '/auth/forgot-password',
  '/auth/verify-otp',
  '/auth/reset-password',
]

class AuthService {
  constructor() {
    this.baseURL = API_BASE_URL
  }

  clearStoredAuth() {
    localStorage.removeItem('user')
    localStorage.removeItem('userId')
  }

  // Helper method to get headers for JSON requests
  getAuthHeaders() {
    return {
      'Content-Type': 'application/json',
    }
  }

  // Helper method to get headers for FormData requests
  getAuthHeadersForFormData() {
    return {}
  }

  // Always include cookies for cross-origin API requests. The access cookie
  // lasts 15 minutes: on a 401, renew it from the refresh cookie and retry once.
  async fetchWithCredentials(url, options = {}) {
    const send = () => fetch(url, { ...options, credentials: 'include' })
    const response = await send()
    if (response.status !== 401 || NO_REFRESH_PATHS.some((p) => String(url).includes(p))) {
      return response
    }
    return (await this.refreshSession()) ? send() : response
  }

  // Renew the access cookie. Concurrent callers share one request, because the
  // refresh token rotates and a second parallel refresh would be rejected.
  refreshSession() {
    if (!this.refreshPromise) {
      this.refreshPromise = fetch(`${this.baseURL}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
      })
        .then((res) => res.ok)
        .catch(() => false)
        .finally(() => {
          this.refreshPromise = null
        })
    }
    return this.refreshPromise
  }

  // Helper method to handle API responses
  async handleResponse(response) {
    if (!response.ok) {
      let errorData = null

      try {
        errorData = await response.json()
      } catch {
        errorData = null
      }

      if (errorData && typeof errorData === 'object') {
        const error = new Error(
          errorData.message ||
            errorData.detail ||
            errorData.error ||
            `HTTP ${response.status}`,
        )
        error.httpStatus = response.status
        Object.assign(error, errorData)
        throw error
      }

      let errorMessage = `HTTP ${response.status}`

      try {
        const errorText = await response.text()
        errorMessage = errorText || errorMessage
      } catch {
        errorMessage = `HTTP ${response.status}: ${response.statusText || 'Unknown error'}`
      }

      const error = new Error(errorMessage)
      error.httpStatus = response.status
      throw error
    }
    return response.json()
  }

  // User Registration
  async register(userData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/register`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(userData),
      },
    )
    return this.handleResponse(response)
  }

  // User Login
  async login(credentials) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/login`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(credentials),
      },
    )
    const data = await this.handleResponse(response)

    if (data.user_id) {
      localStorage.setItem('userId', String(data.user_id))
    }

    return data
  }

  // Logout
  async logout(options = {}) {
    try {
      await this.fetchWithCredentials(`${this.baseURL}/auth/logout`, {
        method: 'POST',
        headers: this.getAuthHeaders(),
        keepalive: options.keepalive === true,
      })
    } catch (error) {
      console.error('Logout error:', error)
    } finally {
      this.clearStoredAuth()
    }
  }

  // Refresh Token
  async refreshToken() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/refresh`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
      },
    )

    return this.handleResponse(response)
  }

  // Forgot Password - Send OTP
  async forgotPassword(email) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/forgot-password`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email }),
      },
    )
    return this.handleResponse(response)
  }

  // Verify OTP
  async verifyOTP(email, otp) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/verify-otp`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, otp }),
      },
    )
    return this.handleResponse(response)
  }

  // Reset Password
  async resetPassword(email, otp, newPassword) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/reset-password`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ email, otp, newPassword }),
      },
    )
    return this.handleResponse(response)
  }

  // Change Password
  async changePassword(currentPassword, newPassword) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/change-password`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ currentPassword, newPassword }),
      },
    )
    return this.handleResponse(response)
  }

  // Get Current User Profile
  async getCurrentUser() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/me`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )

    // A 401 is the normal response for a visitor without a login cookie.
    if (response.status === 401) {
      this.clearStoredAuth()
      return null
    }

    const userData = await this.handleResponse(response)

    if (userData) {
      localStorage.setItem('user', JSON.stringify(userData))
      if (userData.id) {
        localStorage.setItem('userId', String(userData.id))
      }
    }

    return userData
  }

  // Update User Profile
  async updateProfile(userData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/auth/profile`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
        body: JSON.stringify(userData),
      },
    )
    return this.handleResponse(response)
  }

  // Get All Users (Admin only)
  async getAdminClients(params = {}) {
    const queryString = new URLSearchParams(params).toString()
    const url = queryString
      ? `${this.baseURL}/lms/admin/clients/?${queryString}`
      : `${this.baseURL}/lms/admin/clients/`
    const response = await this.fetchWithCredentials(url, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    })
    return this.handleResponse(response)
  }

  async getAllUsers(params = {}) {
    const queryString = new URLSearchParams(params).toString()
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/clients?${queryString}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get User by ID (Admin only)
  async getUserById(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/${userId}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Update User (Admin only)
  async updateUser(userId, userData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/${userId}`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
        body: JSON.stringify(userData),
      },
    )
    return this.handleResponse(response)
  }

  // Delete User (Admin only)
  async deleteUser(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/${userId}`,
      {
        method: 'DELETE',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get User Permissions
  async getUserPermissions(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/${userId}/permissions`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Update User Permissions (Admin only)
  async updateUserPermissions(userId, permissions) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/${userId}/permissions`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ permissions }),
      },
    )
    return this.handleResponse(response)
  }

  // Get User Activity Logs
  async getUserActivityLogs(userId, params = {}) {
    const queryString = new URLSearchParams(params).toString()
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/${userId}/activity?${queryString}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Bulk User Operations
  async bulkUpdateUsers(userIds, updates) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/bulk-update`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ userIds, updates }),
      },
    )
    return this.handleResponse(response)
  }

  async bulkDeleteUsers(userIds) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/admin/users/bulk-delete`,
      {
        method: 'DELETE',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ userIds }),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== ADMIN DASHBOARD APIs ====================

  // Admin Dashboard Overview
  async getAdminDashboard() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/accounts/admin/dashboard/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  async getAdminCalendar({ year, month } = {}) {
    const params =
      year && month
        ? `?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}`
        : ''
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/scheduling/calendar/${params}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Modify User Permissions (Admin Dashboard)
  async getUserPermissionsAdmin(userId = null) {
    const url = userId
      ? `${this.baseURL}/accounts/modify_permissions/${userId}/`
      : `${this.baseURL}/accounts/modify_permissions/`
    const response = await this.fetchWithCredentials(url, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    })
    return this.handleResponse(response)
  }

  async updateUserPermissionsAdmin(userId, permissions) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/accounts/modify_permissions/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ user_id: userId, permissions }),
      },
    )
    return this.handleResponse(response)
  }

  // Suspend User
  async suspendUser(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/accounts/suspend/${userId}/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Approve Trainer
  async approveTrainer(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/accounts/approve_trainer/${userId}/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== PUBLIC LMS APIs (No Authentication Required) ====================

  // Get All Ebooks
  async getAllEbooks() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/ebooks/all/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get Ebook Details
  async getEbookDetails(ebookUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/ebook/details/${ebookUuid}/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get Ebooks by Series
  async getEbooksBySeries(seriesUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/ebook/series/${seriesUuid}/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get All Ebooks with Series Information
  async getPeopleEbooks() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/ebooks/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get People Ebook Details by ID
  async getPeopleEbookDetails(ebookId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/ebook/${ebookId}/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get Service Details for public website
  async getPeopleServiceDetails(serviceId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/service/${serviceId}/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Checkout API
  async checkout(checkoutData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/checkout/`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(checkoutData),
      },
    )
    return this.handleResponse(response)
  }

  // Add to Cart
  async addToCart(ebookUuid, cartId = null) {
    const body = cartId ? { cart_id: cartId } : {}
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/cart/add/${ebookUuid}/`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      },
    )
    return this.handleResponse(response)
  }

  // Get Cart Contents
  async getCartContents(cartId = null) {
    const queryString = cartId ? `?cart_id=${cartId}` : ''
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/cart/${queryString}`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get All Blogs
  async getAllBlogs() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/blogs/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get Blog Details
  async getBlogDetails(slug) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/blog/${slug}/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get All Newsletters
  async getAllNewsletters() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/newsletters/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get Newsletter Details
  async getNewsletterDetails(newsletterUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/newsletter/${newsletterUuid}/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Get All Programs
  async getAllPrograms() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/programs/`,
      {
        method: 'GET',
        headers: { 'Content-Type': 'application/json' },
      },
    )
    return this.handleResponse(response)
  }

  // Public Contact Form
  async submitPublicContactForm(payload) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/comms/contact/`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    )
    return this.handleResponse(response)
  }

  // Newsletter Subscription
  async subscribeNewsletter(email) {
    const payload = {
      subject: 'Newsletter Subscription',
      body: `New newsletter subscription request from: ${email}`,
      subscriber_email: email,
    }
    try {
      const response = await this.fetchWithCredentials(
        `${this.baseURL}/email/`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      return await this.handleResponse(response)
    } catch (err) {
      // Fallback to /comms/email/ if needed
      const fallbackResponse = await this.fetchWithCredentials(
        `${this.baseURL}/comms/email/`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        },
      )
      return await this.handleResponse(fallbackResponse)
    }
  }

  // Schedule Call Appointment
  async scheduleCall(appointmentData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/client/scheduleCall/`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(appointmentData),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== LMS ADMIN APIs (Continued) ====================

  // Admin Services Management
  async getAdminServices() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/services/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Service Details (Admin)
  async getServiceDetails(serviceId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/serviceDetails/${serviceId}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Trainers (Admin)
  async getTrainers() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/trainers/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Create Service (Admin)
  async createServiceAdmin(serviceData) {
    const isFormData = serviceData instanceof FormData
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/service/add/`,
      {
        method: 'POST',
        headers: isFormData
          ? this.getAuthHeadersForFormData()
          : this.getAuthHeaders(),
        body: isFormData ? serviceData : JSON.stringify(serviceData),
      },
    )
    return this.handleResponse(response)
  }

  // Update Service (Admin)
  async updateServiceAdmin(serviceId, serviceData) {
    const isFormData = serviceData instanceof FormData
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/editService/${serviceId}/`,
      {
        method: 'PUT',
        headers: isFormData
          ? this.getAuthHeadersForFormData()
          : this.getAuthHeaders(),
        body: isFormData ? serviceData : JSON.stringify(serviceData),
      },
    )
    return this.handleResponse(response)
  }

  // Delete Service File (Admin)
  async deleteServiceFile(fileId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/service-file/${fileId}/`,
      {
        method: 'DELETE',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Delete Chapter (Admin)
  async deleteChapter(chapterId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/delete-chapter/${chapterId}/`,
      {
        method: 'DELETE',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Admin Ebooks Management
  async getAdminEbooks() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebooks/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Ebook Details (Admin)
  async getAdminEbookDetails(ebookUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebooks/${ebookUuid}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Admin Blogs Management
  async getAdminBlogs() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/blogs/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Blog Details (Admin)
  async getAdminBlogDetails(blogUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/blog/${blogUuid}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Admin Newsletters Management
  async getAdminNewsletters() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/newsletters/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Newsletter Details (Admin)
  async getAdminNewsletterDetails(newsletterUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/newsletter/${newsletterUuid}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Admin Referrals Management
  async getAdminReferrals() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referrals/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Learning Sessions + toolkits for one program. Clients get {locked: true}
  // for programs they have not purchased.
  async getProgramLearningMaterials(programId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/programs/${programId}/learning-materials/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // ---- Client Referrals tab (sales / coaching / admin) ----
  async getStaffClientReferrals() {
    const response = await this.fetchWithCredentials(`${this.baseURL}/lms/staff/client-referrals/`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    })
    return this.handleResponse(response)
  }

  async addStaffClientReferral(data) {
    const response = await this.fetchWithCredentials(`${this.baseURL}/lms/staff/client-referrals/`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      body: JSON.stringify(data),
    })
    return this.handleResponse(response)
  }

  async deleteStaffClientReferral(referralId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/staff/client-referrals/${referralId}/`,
      { method: 'DELETE', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  // ---- Coach/admin content management (programs + learning materials) ----
  async coachContentRequest(path, { method = 'GET', json, form } = {}) {
    const options = { method }
    if (form) {
      options.body = form
      options.headers = this.getAuthHeadersForFormData()
    } else {
      options.headers = this.getAuthHeaders()
      if (json !== undefined) options.body = JSON.stringify(json)
    }
    const response = await this.fetchWithCredentials(`${this.baseURL}/lms/coach/${path}`, options)
    return this.handleResponse(response)
  }

  getCoachPrograms(status = 'active') {
    return this.coachContentRequest(`programs/?status=${encodeURIComponent(status)}`)
  }

  createCoachProgram(data) {
    return this.coachContentRequest('programs/', { method: 'POST', json: data })
  }

  archiveCoachProgram(programId) {
    return this.coachContentRequest(`programs/${programId}/`, { method: 'DELETE' })
  }

  restoreCoachProgram(programId) {
    return this.coachContentRequest(`programs/${programId}/restore/`, { method: 'POST' })
  }

  addLearningSession(programId, { title, summary, pdf }) {
    const form = new FormData()
    form.append('title', title)
    if (summary) form.append('summary', summary)
    if (pdf) form.append('pdf', pdf)
    return this.coachContentRequest(`programs/${programId}/sessions/`, { method: 'POST', form })
  }

  deleteLearningSession(sessionId) {
    return this.coachContentRequest(`sessions/${sessionId}/`, { method: 'DELETE' })
  }

  addSessionToolkitFile(sessionId, file, title = '') {
    const form = new FormData()
    form.append('file', file)
    if (title) form.append('title', title)
    return this.coachContentRequest(`sessions/${sessionId}/files/`, { method: 'POST', form })
  }

  deleteSessionFile(fileId) {
    return this.coachContentRequest(`session-files/${fileId}/`, { method: 'DELETE' })
  }

  addProgramToolkitFile(programId, file, title = '') {
    const form = new FormData()
    form.append('file', file)
    if (title) form.append('title', title)
    return this.coachContentRequest(`programs/${programId}/files/`, { method: 'POST', form })
  }

  deleteProgramFile(fileId) {
    return this.coachContentRequest(`program-files/${fileId}/`, { method: 'DELETE' })
  }

  // Notes for one client (client user id). Coaches/staff get all notes;
  // a client gets only their own notes.
  async getClientNotes(clientUserId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/clients/${clientUserId}/notes/`,
      { method: 'GET', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  async createClientNote(clientUserId, content) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/clients/${clientUserId}/notes/`,
      {
        method: 'POST',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      },
    )
    return this.handleResponse(response)
  }

  // Edit a note you wrote. Returns the saved (new) version of the note.
  async updateClientNote(clientUserId, noteId, content) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/clients/${clientUserId}/notes/${noteId}/`,
      {
        method: 'PUT',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ content }),
      },
    )
    return this.handleResponse(response)
  }

  // Client details for the video call window (staff on the call only).
  async getMeetingClientInfo(meetingId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/scheduling/meetings/${meetingId}/client-info/`,
      { method: 'GET', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  async createReferralPartner(payload) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referral-partners/`,
      {
        method: 'POST',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    )
    return this.handleResponse(response)
  }

  async updateReferralPartner(partnerId, payload) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referral-partners/${partnerId}/`,
      {
        method: 'PATCH',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    )
    return this.handleResponse(response)
  }

  async linkClientReferral(clientUserId, partnerId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/client-referrals/`,
      {
        method: 'POST',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ clientUserId, partnerId }),
      },
    )
    return this.handleResponse(response)
  }

  async setReferralFeeStatus(feeId, status, note, feeAmount) {
    const body = { status }
    if (note !== undefined) body.note = note
    if (feeAmount !== undefined) body.feeAmount = feeAmount
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referral-fees/${feeId}/status/`,
      {
        method: 'POST',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      },
    )
    return this.handleResponse(response)
  }

  // Edit one referral fee's rate (%) and/or amount; status is left unchanged.
  async updateReferralFee(feeId, { feePercent, feeAmount }) {
    const body = {}
    if (feePercent !== undefined) body.feePercent = feePercent
    if (feeAmount !== undefined) body.feeAmount = feeAmount
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referral-fees/${feeId}/`,
      {
        method: 'PATCH',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      },
    )
    return this.handleResponse(response)
  }

  // ---- Meeting recordings (participants only) ----
  async getRecordings(meetingId) {
    const query = meetingId ? `?meetingId=${encodeURIComponent(meetingId)}` : ''
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/scheduling/recordings/${query}`,
      { method: 'GET', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  async getRecording(recordingId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/scheduling/recordings/${recordingId}/`,
      { method: 'GET', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  // ---- Program sales contracts (coaches/admin manage; sales download + send) ----
  async getProgramContracts() {
    const response = await this.fetchWithCredentials(`${this.baseURL}/lms/program-contracts/`, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    })
    return this.handleResponse(response)
  }

  async uploadProgramContract(programId, file, title) {
    const formData = new FormData()
    formData.append('programId', programId)
    formData.append('file', file)
    if (title) formData.append('title', title)
    const response = await this.fetchWithCredentials(`${this.baseURL}/lms/program-contracts/`, {
      method: 'POST',
      headers: this.getAuthHeadersForFormData(),
      body: formData,
    })
    return this.handleResponse(response)
  }

  // Rename and/or replace the file of a contract (coaches/admin).
  async updateProgramContract(contractId, { title, file } = {}) {
    const formData = new FormData()
    if (title !== undefined) formData.append('title', title)
    if (file) formData.append('file', file)
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/program-contracts/${contractId}/`,
      { method: 'PATCH', headers: this.getAuthHeadersForFormData(), body: formData },
    )
    return this.handleResponse(response)
  }

  // Clients the logged-in user may send a contract to.
  async getContractRecipients() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/program-contracts/recipients/`,
      { method: 'GET', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  async deleteProgramContract(contractId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/program-contracts/${contractId}/`,
      { method: 'DELETE', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  // Downloads through the logged-in session and saves the file in the browser.
  async downloadProgramContract(contractId, fileName) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/program-contracts/${contractId}/download/`,
      { method: 'GET', headers: this.getAuthHeadersForFormData() },
    )
    if (!response.ok) return this.handleResponse(response)
    const blob = await response.blob()
    const url = window.URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = fileName || 'contract'
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(url)
    return true
  }

  async sendProgramContract(contractId, clientUserId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/program-contracts/${contractId}/send/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ clientUserId }),
      },
    )
    return this.handleResponse(response)
  }

  // ---- Edit client contact details (admin / assigned sales) ----
  async getClientEditDetails(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/clients/${userId}/edit/`,
      { method: 'GET', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  async updateClientDetails(userId, payload) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/clients/${userId}/edit/`,
      {
        method: 'PATCH',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      },
    )
    return this.handleResponse(response)
  }

  async resendClientLogin(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/clients/${userId}/resend-login/`,
      { method: 'POST', headers: this.getAuthHeaders() },
    )
    return this.handleResponse(response)
  }

  // Edit the Referrals Management page description (empty string = default text).
  async updateReferralPageText(introText) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referrals/page-text/`,
      {
        method: 'PUT',
        headers: { ...this.getAuthHeaders(), 'Content-Type': 'application/json' },
        body: JSON.stringify({ introText }),
      },
    )
    return this.handleResponse(response)
  }

  // Get Referral Details (Admin)
  async getAdminReferralDetails(referralId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/referrals/${referralId}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Admin Ebook Series Management
  async getAdminEbookSeries() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebook-series/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  async createEbookSeries(seriesData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebook-series/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify(seriesData),
      },
    )
    return this.handleResponse(response)
  }

  // Create Ebook (Admin)
  async createEbookAdmin(ebookData) {
    const isFormData = ebookData instanceof FormData
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebook/add/`,
      {
        method: 'POST',
        headers: isFormData
          ? this.getAuthHeadersForFormData()
          : this.getAuthHeaders(),
        body: isFormData ? ebookData : JSON.stringify(ebookData),
      },
    )
    return this.handleResponse(response)
  }

  // Update Ebook (Admin)
  async updateEbookAdmin(ebookUuid, ebookData) {
    const isFormData = ebookData instanceof FormData
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebook/edit/${ebookUuid}/`,
      {
        method: 'PUT',
        headers: isFormData
          ? this.getAuthHeadersForFormData()
          : this.getAuthHeaders(),
        body: isFormData ? ebookData : JSON.stringify(ebookData),
      },
    )
    return this.handleResponse(response)
  }

  // Toggle Ebook Status (Admin)
  async toggleEbookStatus(ebookUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebook/toggle-status/${ebookUuid}/`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Ebook Purchase History (Admin)
  async getEbookPurchaseHistory(ebookUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/ebook/history/${ebookUuid}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Create Blog (Admin)
  async createBlogAdmin(blogData) {
    const isFormData = blogData instanceof FormData
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/blog/add/`,
      {
        method: 'POST',
        headers: isFormData
          ? this.getAuthHeadersForFormData()
          : this.getAuthHeaders(),
        body: isFormData ? blogData : JSON.stringify(blogData),
      },
    )
    return this.handleResponse(response)
  }

  // Update Blog (Admin)
  async updateBlogAdmin(blogUuid, blogData) {
    const isFormData = blogData instanceof FormData
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/blog/edit/${blogUuid}/`,
      {
        method: 'PUT',
        headers: isFormData
          ? this.getAuthHeadersForFormData()
          : this.getAuthHeaders(),
        body: isFormData ? blogData : JSON.stringify(blogData),
      },
    )
    return this.handleResponse(response)
  }

  // Toggle Blog Status (Admin)
  async toggleBlogStatus(blogUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/blog/toggle-status/${blogUuid}/`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Create Newsletter (Admin)
  async createNewsletterAdmin(newsletterData) {
    const isFormData = newsletterData instanceof FormData
    try {
      const url = `${this.baseURL}/lms/admin/newsletter/add/`
      const headers = isFormData
        ? this.getAuthHeadersForFormData()
        : this.getAuthHeaders()

      console.log('Newsletter API Request:')
      console.log('URL:', url)
      console.log('Method: POST')
      console.log('Headers:', headers)
      console.log('Is FormData:', isFormData)

      const response = await this.fetchWithCredentials(url, {
        method: 'POST',
        headers: headers,
        body: isFormData ? newsletterData : JSON.stringify(newsletterData),
      })

      console.log('Response status:', response.status)
      console.log(
        'Response headers:',
        Object.fromEntries(response.headers.entries()),
      )

      return this.handleResponse(response)
    } catch (error) {
      console.error('Network error in createNewsletterAdmin:', error)
      throw error
    }
  }

  // Update Newsletter (Admin)
  async updateNewsletterAdmin(newsletterUuid, newsletterData) {
    const isFormData = newsletterData instanceof FormData
    try {
      const response = await this.fetchWithCredentials(
        `${this.baseURL}/lms/admin/newsletter/edit/${newsletterUuid}/`,
        {
          method: 'PUT',
          headers: isFormData
            ? this.getAuthHeadersForFormData()
            : this.getAuthHeaders(),
          body: isFormData ? newsletterData : JSON.stringify(newsletterData),
        },
      )
      return this.handleResponse(response)
    } catch (error) {
      console.error('Network error in updateNewsletterAdmin:', error)
      throw error
    }
  }

  // Toggle Newsletter Status (Admin)
  async toggleNewsletterStatus(newsletterUuid) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/admin/newsletter/toggle-status/${newsletterUuid}/`,
      {
        method: 'PUT',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Check if user is authenticated
  isAuthenticated() {
    return !!localStorage.getItem('userId')
  }

  // Get stored user data
  getUser() {
    const user = localStorage.getItem('user')
    return user ? JSON.parse(user) : null
  }

  // Get user role
  getUserRole() {
    const user = this.getUser()
    return user?.role || null
  }

  // SALES DASHBOARD APIS -> START

  async getSalesDashboard() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/dashboard/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  async getNewClients() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/clients/new/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  async createSalesClient(clientData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/clients/create/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify(clientData),
      },
    )
    return this.handleResponse(response)
  }

  // Assign 6 TCI Executive Assessments to new paid client
  async assignClientAssessments(userId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/clients/${userId}/assign-assessments/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Existing Clients Data
  async getExistingClients() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/clients/existing/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Leads Data
  async getLeads() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/clients/leads/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Sales Calendar Data
  async getSalesCalendar({ year, month } = {}) {
    const params =
      year && month
        ? `?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}`
        : ''
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/calendar/${params}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // SALES DASHBOARD APIS -> END

  // Assign lead to sales user
  async assignLeadToSelf(leadId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/assign-sales/${leadId}/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          sales_user_id: localStorage.getItem('userId'), // Will need to be set when logging in
        }),
      },
    )
    return this.handleResponse(response)
  }

  // Schedule meeting with a lead
  async scheduleMeetingWithLead(meetingData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/sales/schedule-meeting/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          date: meetingData.date,
          time: meetingData.time,
          client_id: meetingData.clientId,
          meeting_type: meetingData.meetingType,
          notes: meetingData.notes,
        }),
      },
    )
    return this.handleResponse(response)
  }

  async createSalesPaymentLink({
    leadId,
    amount,
    currency = 'usd',
    programId,
    leadEmail,
  }) {
    const body = {
      lead_id: leadId,
      amount,
      currency: String(currency || 'usd').toLowerCase(),
      program_id: programId,
    }

    if (leadEmail) {
      body.lead_email = leadEmail
    }

    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/sales/create-payment-link/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify(body),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== NOTIFICATIONS APIs ====================

  // Get unread notification count
  async getNotificationCount() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/comms/notifications/count/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get all notifications with pagination
  async getNotifications(params = {}) {
    const queryString = new URLSearchParams(params).toString()
    const url = queryString
      ? `${this.baseURL}/comms/notifications/?${queryString}`
      : `${this.baseURL}/comms/notifications/`

    const response = await this.fetchWithCredentials(url, {
      method: 'GET',
      headers: this.getAuthHeaders(),
    })
    return this.handleResponse(response)
  }

  // Mark all notifications as read
  async markAllNotificationsAsRead() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/comms/notifications/mark-all-read/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Mark single notification as read
  async markNotificationAsRead(notificationId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/comms/notifications/${notificationId}/mark-read/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== COACHING DASHBOARD APIs ====================

  // Get coaching dashboard data
  async getCoachingDashboard() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/trainer/dashboard/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get coaching clients data
  async getCoachingClients() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/trainer/clients/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get coaching client details
  async getCoachingClientDetails(clientId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/trainer/clients/${clientId}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Save/update coaching client assessment results to master database
  async saveCoachingClientAssessment(clientId, payload) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/trainer/clients/${clientId}/assessments/`,
      {
        method: 'POST',
        headers: {
          ...this.getAuthHeaders(),
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(payload),
      },
    )
    return this.handleResponse(response)
  }

  // Get coaching calendar data
  async getCoachingCalendar({ year, month } = {}) {
    const params =
      year && month
        ? `?year=${encodeURIComponent(year)}&month=${encodeURIComponent(month)}`
        : ''
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/trainer/calendar/${params}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== CHAT APIs ====================

  // Initiate chat
  async initiateChat(userId, initiatorId, title = 'Client Support') {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/chats/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          userId,
          initiatorId,
          title,
        }),
      },
    )
    return this.handleResponse(response)
  }

  // Get chat messages
  async getChatMessages(chatId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/messaging/sessions/${chatId}/messages/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Send chat message
  async sendChatMessage(chatId, text, senderId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/people/chats/${chatId}/messages/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({ text, senderId }),
      },
    )
    return this.handleResponse(response)
  }

  async getSalesAllPrograms() {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/sales/programs/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // ==================== STRIPE PAYMENT APIs ====================

  // Create Payment Intent (for Stripe)
  async createPaymentIntent(amount, items, metadata = {}) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/create-payment-intent/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          amount: amount, // Send amount in dollars, backend will convert to cents
          items,
          metadata,
        }),
      },
    )
    return this.handleResponse(response)
  }

  // Confirm Payment (after Stripe confirmation)
  async confirmPayment(paymentIntentId, orderData) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/confirm-payment/`,
      {
        method: 'POST',
        headers: this.getAuthHeaders(),
        body: JSON.stringify({
          stripe_payment_intent_id: paymentIntentId,
          ...orderData,
        }),
      },
    )
    return this.handleResponse(response)
  }

  // Get Payment History
  async getPaymentHistory(params = {}) {
    const queryString = new URLSearchParams(params).toString()
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/payment-history/?${queryString}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Get Order Details
  async getOrderDetails(orderId) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}/lms/people/orders/${orderId}/`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }

  // Generic GET method for any API endpoint
  async get(endpoint) {
    const response = await this.fetchWithCredentials(
      `${this.baseURL}${endpoint}`,
      {
        method: 'GET',
        headers: this.getAuthHeaders(),
      },
    )
    return this.handleResponse(response)
  }
}

export default new AuthService()
