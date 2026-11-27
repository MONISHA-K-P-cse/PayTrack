/**
 * PayTrack Dashboard Controller
 * Fetches and renders account balance, summary totals, and latest transactions.
 * Strict XSS defense: Untrusted data is rendered exclusively via textContent.
 */

document.addEventListener("DOMContentLoaded", async () => {
  // 1. Guard page and populate user info
  const user = await Auth.requireAuth();
  if (!user) return;

  const welcomeHeading = document.getElementById("welcome-user");
  if (welcomeHeading) {
    welcomeHeading.textContent = `Welcome, ${user.full_name}`;
  }

  // 2. Fetch dashboard summary from backend
  await loadDashboardSummary();
});

async function loadDashboardSummary() {
  const loadingIndicator = document.getElementById("summary-loading");
  const dashboardContent = document.getElementById("dashboard-content");
  const alertBox = document.getElementById("dashboard-alert");

  try {
    const res = await API.get("/api/transactions/summary");

    if (!res.success) {
      if (alertBox) {
        alertBox.textContent = res.error || "Failed to load dashboard data.";
        alertBox.className = "alert alert-danger";
        alertBox.style.display = "block";
      }
      if (loadingIndicator) loadingIndicator.style.display = "none";
      return;
    }

    const summary = res.data.summary;

    // Render Metrics safely with textContent
    document.getElementById("metric-balance").textContent = `₹${summary.current_balance}`;
    document.getElementById("metric-sent").textContent = `₹${summary.total_sent}`;
    document.getElementById("metric-received").textContent = `₹${summary.total_received}`;
    document.getElementById("metric-count").textContent = String(summary.successful_transaction_count);

    // Render Latest Transactions Table
    renderLatestTransactions(summary.latest_transactions || []);

    if (loadingIndicator) loadingIndicator.style.display = "none";
    if (dashboardContent) dashboardContent.style.display = "block";

  } catch (err) {
    if (alertBox) {
      alertBox.textContent = "Error connecting to server. Please refresh.";
      alertBox.className = "alert alert-danger";
      alertBox.style.display = "block";
    }
    if (loadingIndicator) loadingIndicator.style.display = "none";
  }
}

/**
 * Safely renders the latest 5 transactions table using DOM manipulation.
 * @param {Array} transactions
 */
function renderLatestTransactions(transactions) {
  const tbody = document.getElementById("latest-tx-body");
  const emptyMsg = document.getElementById("no-tx-message");
  const table = document.getElementById("latest-tx-table");

  if (!tbody) return;
  tbody.textContent = ""; // Clear existing rows

  if (!transactions || transactions.length === 0) {
    if (table) table.style.display = "none";
    if (emptyMsg) emptyMsg.style.display = "block";
    return;
  }

  if (table) table.style.display = "table";
  if (emptyMsg) emptyMsg.style.display = "none";

  transactions.forEach((tx) => {
    const row = document.createElement("tr");

    // 1. Transaction ID
    const cellId = document.createElement("td");
    cellId.textContent = `#${tx.transaction_id}`;
    row.appendChild(cellId);

    // 2. Direction Badge
    const cellDir = document.createElement("td");
    const badgeDir = document.createElement("span");
    badgeDir.className = tx.direction === "SENT" ? "badge badge-sent" : "badge badge-received";
    badgeDir.textContent = tx.direction;
    cellDir.appendChild(badgeDir);
    row.appendChild(cellDir);

    // 3. Counterparty
    const cellParty = document.createElement("td");
    const partyName = document.createElement("div");
    partyName.style.fontWeight = "600";
    partyName.textContent = tx.counterparty_name || "Unknown";
    const partyEmail = document.createElement("div");
    partyEmail.className = "form-text";
    partyEmail.textContent = tx.counterparty_email || "";
    cellParty.appendChild(partyName);
    cellParty.appendChild(partyEmail);
    row.appendChild(cellParty);

    // 4. Amount
    const cellAmount = document.createElement("td");
    cellAmount.style.fontWeight = "600";
    cellAmount.textContent = `₹${tx.amount}`;
    row.appendChild(cellAmount);

    // 5. Status Badge
    const cellStatus = document.createElement("td");
    const badgeStatus = document.createElement("span");
    if (tx.status === "SUCCESS") {
      badgeStatus.className = "badge badge-success";
    } else if (tx.status === "FAILED") {
      badgeStatus.className = "badge badge-failed";
    } else if (tx.status === "FLAGGED") {
      badgeStatus.className = "badge badge-flagged";
    } else {
      badgeStatus.className = "badge";
    }
    badgeStatus.textContent = tx.status;
    cellStatus.appendChild(badgeStatus);
    row.appendChild(cellStatus);

    // 6. Date / Timestamp
    const cellDate = document.createElement("td");
    cellDate.textContent = tx.created_at || "";
    row.appendChild(cellDate);

    tbody.appendChild(row);
  });
}
