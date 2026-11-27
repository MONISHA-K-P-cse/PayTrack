/**
 * PayTrack Authentication & Session Management Module
 */

const Auth = {
  isAuthenticated() {
    return Boolean(API.getToken());
  },

  /**
   * Guards protected pages (dashboard, send_money, transactions).
   * Redirects to login.html if unauthenticated.
   * Fetches user profile to populate header and verify session.
   */
  async requireAuth() {
    if (!this.isAuthenticated()) {
      window.location.href = "/login.html";
      return null;
    }

    const res = await API.get("/api/users/me");
    if (!res.success) {
      API.clearToken();
      window.location.href = "/login.html";
      return null;
    }

    this.updateUserNavbar(res.data.user);
    return res.data.user;
  },

  /**
   * Guards guest pages (login, register).
   * Redirects to dashboard.html if already authenticated.
   */
  requireGuest() {
    if (this.isAuthenticated()) {
      window.location.href = "/dashboard.html";
    }
  },

  /**
   * Alias for requireGuest() to guarantee compatibility across views.
   */
  redirectIfLoggedIn() {
    this.requireGuest();
  },

  /**
   * Sets the authentication token.
   * @param {string} token
   */
  setToken(token) {
    API.setToken(token);
  },

  /**
   * Stores current user object in session storage.
   * @param {object} user
   */
  setUser(user) {
    if (user) {
      sessionStorage.setItem("paytrack_user", JSON.stringify(user));
    }
  },

  /**
   * Retrieves stored user object.
   * @returns {object|null}
   */
  getUser() {
    try {
      const data = sessionStorage.getItem("paytrack_user");
      return data ? JSON.parse(data) : null;
    } catch {
      return null;
    }
  },

  /**
   * Clears token and user info, then redirects to login page.
   */
  logout() {
    API.clearToken();
    sessionStorage.removeItem("paytrack_user");
    window.location.href = "/login.html";
  },

  /**
   * Safely renders user info into navbar using textContent.
   * @param {{full_name: string, email: string}} user
   */
  updateUserNavbar(user) {
    const userElement = document.getElementById("nav-user-info");
    if (userElement && user) {
      userElement.textContent = `${user.full_name} (${user.email})`;
    }

    const logoutBtn = document.getElementById("nav-logout-btn");
    if (logoutBtn) {
      logoutBtn.addEventListener("click", (e) => {
        e.preventDefault();
        this.logout();
      });
    }
  }
};
