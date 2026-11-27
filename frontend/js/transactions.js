/**
 * PayTrack Transactions History & Detail Controller
 * Handles paginated history across Sent, Received, and Combined views,
 * and inline detail inspection with zero-trust authorization verification.
 */

let currentView = "all"; // 'all', 'sent', 'received'
let currentPage = 1;
const PAGE_LIMIT = 10;
let totalPages = 1;

document.addEventListener("DOMContentLoaded", async () => {
  const user = await Auth.requireAuth();
  if (!user) return;

  setupTabs();
  setupPaginationControls();
  await loadTransactions();
});

function setupTabs() {
  const tabButtons = document.querySelectorAll(".tab-btn");
  tabButtons.forEach((btn) => {
    btn.addEventListener("click", async () => {
      tabButtons.forEach((b) => b.classList.remove("active"));
      btn.classList.add("active");
      currentView = btn.dataset.view;
      currentPage = 1;
      closeDetailBox();
      await loadTransactions();
    });
  });
}

function setupPaginationControls() {
  const prevBtn = document.getElementById("prev-page-btn");
  const nextBtn = document.getElementById("next-page-btn");

  if (prevBtn) {
    prevBtn.addEventListener("click", async () => {
      if (currentPage > 1) {
        currentPage--;
        closeDetailBox();
        await loadTransactions();
      }
    });
  }

  if (nextBtn) {
    nextBtn.addEventListener("click", async () => {
      if (currentPage < totalPages) {
        currentPage++;
        closeDetailBox();
        await loadTransactions();
      }
    });
  }
}

async function loadTransactions() {
  const tbody = document.getElementById("tx-table-body");
  const emptyState = document.getElementById("empty-state");
  const table = document.getElementById("history-table");
  const loadingIndicator = document.getElementById("tx-loading");

  if (loadingIndicator) loadingIndicator.style.display = "block";
  if (table) table.style.display = "none";
  if (emptyState) emptyState.style.display = "none";

  let endpoint = `/api/transactions?type=${currentView}&page=${currentPage}&limit=${PAGE_LIMIT}`;
  if (currentView === "sent") {
    endpoint = `/api/transactions/sent?page=${currentPage}&limit=${PAGE_LIMIT}`;
  } else if (currentView === "received") {
    endpoint = `/api/transactions/received?page=${currentPage}&limit=${PAGE_LIMIT}`;
  }

  try {
    const res = await API.get(endpoint);
    if (loadingIndicator) loadingIndicator.style.display = "none";

    if (!res.success) {
      if (emptyState) {
        emptyState.textContent = res.error || "Failed to load transactions.";
        emptyState.style.display = "block";
      }
      return;
    }

    const transactions = res.data.transactions || [];
    const pagination = res.data.pagination || { page: 1, total_pages: 1, total_count: 0 };

    totalPages = pagination.total_pages || 1;
    currentPage = pagination.page || 1;

    updatePaginationDisplay(pagination);

    if (transactions.length === 0) {
      if (emptyState) {
        emptyState.textContent = "No transactions found in this view.";
        emptyState.style.display = "block";
      }
      return;
    }

    if (table) table.style.display = "table";
    renderTableRows(transactions);

  } catch (err) {
    if (loadingIndicator) loadingIndicator.style.display = "none";
    if (emptyState) {
      emptyState.textContent = "Error loading transactions. Please refresh.";
      emptyState.style.display = "block";
    }
  }
}

function updatePaginationDisplay(pagination) {
  const pageInfo = document.getElementById("page-info");
  const prevBtn = document.getElementById("prev-page-btn");
  const nextBtn = document.getElementById("next-page-btn");

  if (pageInfo) {
    pageInfo.textContent = `Page ${pagination.page} of ${pagination.total_pages} (${pagination.total_count} total)`;
  }

  if (prevBtn) {
    prevBtn.disabled = pagination.page <= 1;
  }

  if (nextBtn) {
    nextBtn.disabled = pagination.page >= pagination.total_pages;
  }
}

function renderTableRows(transactions) {
  const tbody = document.getElementById("tx-table-body");
  if (!tbody) return;
  tbody.textContent = ""; // Clear existing

  transactions.forEach((tx) => {
    const row = document.createElement("tr");

    // 1. Transaction ID
    const cellId = document.createElement("td");
    cellId.textContent = `#${tx.transaction_id}`;
    row.appendChild(cellId);

    // 2. Type / Direction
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
    const partyEmail = document.createElement("div");
    partyEmail.className = "form-text";

    if (tx.direction === "SENT") {
      partyName.textContent = tx.receiver_name || "Unknown";
      partyEmail.textContent = tx.receiver_email || "";
    } else {
      partyName.textContent = tx.sender_name || "Unknown";
      partyEmail.textContent = tx.sender_email || "";
    }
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

    // 6. Timestamp
    const cellDate = document.createElement("td");
    cellDate.textContent = tx.created_at || "";
    row.appendChild(cellDate);

    // 7. Actions (Detail Inspection)
    const cellAction = document.createElement("td");
    const inspectBtn = document.createElement("button");
    inspectBtn.className = "btn btn-secondary btn-sm";
    inspectBtn.textContent = "View Detail";
    inspectBtn.addEventListener("click", () => inspectTransaction(tx.transaction_id));
    cellAction.appendChild(inspectBtn);
    row.appendChild(cellAction);

    tbody.appendChild(row);
  });
}

async function inspectTransaction(transactionId) {
  const detailBox = document.getElementById("transaction-detail-box");
  const detailAlert = document.getElementById("detail-error");

  if (!detailBox) return;

  detailAlert.style.display = "none";
  detailBox.style.display = "block";
  detailBox.scrollIntoView({ behavior: "smooth" });

  document.getElementById("d-tx-id").textContent = `#${transactionId}`;
  document.getElementById("d-status").textContent = "Loading...";
  document.getElementById("d-direction").textContent = "";
  document.getElementById("d-amount").textContent = "";
  document.getElementById("d-sender").textContent = "";
  document.getElementById("d-receiver").textContent = "";
  document.getElementById("d-key").textContent = "";
  document.getElementById("d-date").textContent = "";
  document.getElementById("d-fraud-row").style.display = "none";

  try {
    const res = await API.get(`/api/transactions/${transactionId}`);

    if (!res.success) {
      detailAlert.textContent = res.error || "Unable to retrieve transaction details.";
      detailAlert.style.display = "block";
      return;
    }

    const tx = res.data.transaction;

    document.getElementById("d-status").textContent = tx.status;
    document.getElementById("d-direction").textContent = tx.direction;
    document.getElementById("d-amount").textContent = `₹${tx.amount}`;
    document.getElementById("d-sender").textContent = `${tx.sender_name} (${tx.sender_email})`;
    document.getElementById("d-receiver").textContent = `${tx.receiver_name} (${tx.receiver_email})`;
    document.getElementById("d-key").textContent = tx.idempotency_key;
    document.getElementById("d-date").textContent = tx.created_at;

    if (tx.fraud_reason) {
      document.getElementById("d-fraud-row").style.display = "flex";
      document.getElementById("d-fraud-reason").textContent = tx.fraud_reason;
    }

  } catch (err) {
    detailAlert.textContent = "Error fetching details.";
    detailAlert.style.display = "block";
  }
}

function closeDetailBox() {
  const detailBox = document.getElementById("transaction-detail-box");
  if (detailBox) {
    detailBox.style.display = "none";
  }
}

window.closeDetailBox = closeDetailBox;
