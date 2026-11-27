/**
 * PayTrack API Client Module
 * Centralizes HTTP requests, Bearer token injection, JSON parsing,
 * and unified error extraction.
 */

const API = {
  TOKEN_KEY: "paytrack_token",

  getToken() {
    return sessionStorage.getItem(this.TOKEN_KEY);
  },

  setToken(token) {
    if (token) {
      sessionStorage.setItem(this.TOKEN_KEY, token);
    }
  },

  clearToken() {
    sessionStorage.removeItem(this.TOKEN_KEY);
  },

  /**
   * Performs an HTTP request with JSON serialization and token handling.
   * @param {string} endpoint - API path (e.g. '/api/transactions/summary')
   * @param {object} options - Fetch options (method, body, etc.)
   * @returns {Promise<{success: boolean, data?: any, error?: string, status: number}>}
   */
  async request(endpoint, options = {}) {
    const url = endpoint.startsWith("http") ? endpoint : endpoint;
    const headers = {
      "Content-Type": "application/json",
      ...(options.headers || {})
    };

    const token = this.getToken();
    if (token) {
      headers["Authorization"] = `Bearer ${token}`;
    }

    const config = {
      method: options.method || "GET",
      headers
    };

    if (options.body && typeof options.body === "object") {
      config.body = JSON.stringify(options.body);
    }

    try {
      const response = await fetch(url, config);
      const status = response.status;

      // Handle unauthenticated state on protected endpoints
      if (status === 401) {
        this.clearToken();
        // Redirect to login if not already on login or register page
        const path = window.location.pathname;
        if (!path.endsWith("login.html") && !path.endsWith("register.html") && !path.endsWith("index.html") && path !== "/") {
          window.location.href = "/login.html";
          return { success: false, error: "Session expired. Please log in again.", status: 401 };
        }
      }

      let data = null;
      const contentType = response.headers.get("content-type");
      if (contentType && contentType.includes("application/json")) {
        data = await response.json();
      }

      if (!response.ok) {
        const errorMsg = (data && data.error) ? data.error : `Request failed with status ${status}`;
        return { success: false, error: errorMsg, status, data };
      }

      return { success: true, data, status };
    } catch (err) {
      return {
        success: false,
        error: "Network error: Unable to connect to server.",
        status: 0
      };
    }
  },

  get(endpoint) {
    return this.request(endpoint, { method: "GET" });
  },

  post(endpoint, body) {
    return this.request(endpoint, { method: "POST", body });
  }
};
