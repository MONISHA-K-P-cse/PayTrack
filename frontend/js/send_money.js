/**
 * PayTrack Send Money Controller
 * Handles two-stage payment flow:
 * 1. Normalized receiver email lookup & confirmation
 * 2. Idempotent payment submission with inline business outcome rendering
 */

let resolvedReceiver = null;
let currentIdempotencyKey = null;
let currentUser = null;

document.addEventListener("DOMContentLoaded", async () => {
  currentUser = await Auth.requireAuth();
  if (!currentUser) return;

  generateNewIdempotencyKey();

  const lookupBtn = document.getElementById("lookup-btn");
  const receiverInput = document.getElementById("receiver-email");
  const sendForm = document.getElementById("payment-form");

  if (lookupBtn) {
    lookupBtn.addEventListener("click", handleReceiverLookup);
  }

  if (receiverInput) {
    receiverInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        e.preventDefault();
        handleReceiverLookup();
      }
    });
  }

  if (sendForm) {
    sendForm.addEventListener("submit", handlePaymentSubmit);
  }
});

function generateNewIdempotencyKey() {
  if (window.crypto && crypto.randomUUID) {
    currentIdempotencyKey = `pt-${crypto.randomUUID()}`;
  } else {
    currentIdempotencyKey = `pt-${Date.now()}-${Math.random().toString(36).substring(2, 12)}`;
  }

  const keyDisplay = document.getElementById("idempotency-key-display");
  if (keyDisplay) {
    keyDisplay.textContent = currentIdempotencyKey;
  }
}

async function handleReceiverLookup() {
  const emailInput = document.getElementById("receiver-email");
  const lookupBtn = document.getElementById("lookup-btn");
  const lookupAlert = document.getElementById("lookup-alert");
  const receiverCard = document.getElementById("resolved-receiver-card");
  const paymentSection = document.getElementById("payment-inputs-section");

  const email = emailInput.value.trim();
  lookupAlert.style.display = "none";
  receiverCard.style.display = "none";
  paymentSection.style.display = "none";
  resolvedReceiver = null;

  if (!email) {
    showLookupAlert("Please enter an email address to look up.", "danger");
    return;
  }

  if (currentUser && currentUser.email && currentUser.email.toLowerCase() === email.toLowerCase()) {
    showLookupAlert("Self-transfer prohibited: You cannot send money to yourself.", "danger");
    return;
  }

  lookupBtn.disabled = true;
  lookupBtn.textContent = "Verifying...";

  try {
    const res = await API.get(`/api/users/lookup?email=${encodeURIComponent(email)}`);

    lookupBtn.disabled = false;
    lookupBtn.textContent = "Verify Receiver";

    if (!res.success) {
      showLookupAlert(res.error || "User not found with this email.", "danger");
      return;
    }

    resolvedReceiver = res.data.user;

    // Display confirmed receiver details
    document.getElementById("resolved-name").textContent = resolvedReceiver.full_name;
    document.getElementById("resolved-email").textContent = resolvedReceiver.email;
    document.getElementById("resolved-id").textContent = `#${resolvedReceiver.user_id}`;

    receiverCard.style.display = "block";
    paymentSection.style.display = "block";

  } catch (err) {
    lookupBtn.disabled = false;
    lookupBtn.textContent = "Verify Receiver";
    showLookupAlert("Failed to connect to receiver lookup service.", "danger");
  }
}

function showLookupAlert(message, type) {
  const alertBox = document.getElementById("lookup-alert");
  alertBox.textContent = message;
  alertBox.className = `alert alert-${type}`;
  alertBox.style.display = "block";
}

async function handlePaymentSubmit(e) {
  e.preventDefault();

  const outcomeBox = document.getElementById("payment-outcome-box");
  const submitBtn = document.getElementById("send-btn");
  const amountInput = document.getElementById("amount");

  outcomeBox.style.display = "none";

  if (!resolvedReceiver) {
    showOutcomeAlert("Please verify a registered receiver before submitting payment.", "danger");
    return;
  }

  const rawAmount = amountInput.value.trim();

  // Strict client-side regex check matching backend validator
  const amountRegex = /^\d+(\.\d{1,2})?$/;
  if (!amountRegex.test(rawAmount) || parseFloat(rawAmount) <= 0) {
    showOutcomeAlert("Invalid amount. Must be a positive number with at most 2 decimal places (e.g. 500.00).", "danger");
    return;
  }

  submitBtn.disabled = true;
  submitBtn.textContent = "Processing Transaction...";

  const payload = {
    receiver_user_id: resolvedReceiver.user_id,
    amount: rawAmount,
    idempotency_key: currentIdempotencyKey
  };

  try {
    const res = await API.post("/api/payments", payload);

    submitBtn.disabled = false;
    submitBtn.textContent = "Confirm & Send Transfer";

    if (!res.success) {
      showOutcomeAlert(res.error || "Payment failed to process.", "danger");
      return;
    }

    const tx = res.data;
    renderPaymentOutcome(tx);

    // Refresh idempotency key for subsequent transfers
    generateNewIdempotencyKey();

  } catch (err) {
    submitBtn.disabled = false;
    submitBtn.textContent = "Confirm & Send Transfer";
    showOutcomeAlert("A network error occurred. Please check your transaction history before retrying.", "danger");
  }
}

function showOutcomeAlert(message, type) {
  const box = document.getElementById("payment-outcome-box");
  box.textContent = message;
  box.className = `alert alert-${type}`;
  box.style.display = "block";
}

function renderPaymentOutcome(tx) {
  const box = document.getElementById("payment-outcome-box");
  box.textContent = ""; // Clear
  box.style.display = "block";

  let alertType = "info";
  if (tx.status === "SUCCESS") alertType = "success";
  else if (tx.status === "FAILED") alertType = "danger";
  else if (tx.status === "FLAGGED") alertType = "warning";

  box.className = `alert alert-${alertType}`;

  // Heading
  const heading = document.createElement("div");
  heading.style.fontWeight = "700";
  heading.style.fontSize = "1rem";
  heading.style.marginBottom = "0.35rem";
  heading.textContent = `Transaction Result: ${tx.status}`;
  box.appendChild(heading);

  // Message
  const msgP = document.createElement("p");
  msgP.textContent = tx.message || "";
  box.appendChild(msgP);

  // Meta details list
  const details = document.createElement("div");
  details.style.fontSize = "0.85rem";
  details.style.marginTop = "0.5rem";

  const txIdLine = document.createElement("div");
  txIdLine.textContent = `Transaction ID: #${tx.transaction_id}`;
  details.appendChild(txIdLine);

  const amountLine = document.createElement("div");
  amountLine.textContent = `Amount: ₹${tx.amount}`;
  details.appendChild(amountLine);

  if (tx.idempotent_replay) {
    const replayNotice = document.createElement("div");
    replayNotice.style.fontStyle = "italic";
    replayNotice.style.marginTop = "0.25rem";
    replayNotice.textContent = "ℹ️ This was an idempotent replay of a previously submitted payment request.";
    details.appendChild(replayNotice);
  }

  box.appendChild(details);
}
