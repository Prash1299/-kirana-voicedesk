import { useCallback, useEffect, useRef, useState } from "react";
import "./App.css";
import { speak, voiceOrderPreview } from "./tts";

const API_BASE = import.meta.env.VITE_API_BASE ?? "http://localhost:8000";

const STATUS = {
  IDLE: "idle",
  RECORDING: "recording",
  PROCESSING: "processing",
  SUCCESS: "success",
  ERROR: "error",
};

const STATUS_LABEL = {
  [STATUS.IDLE]: "Ready when you are",
  [STATUS.RECORDING]: "Listening to your order",
  [STATUS.PROCESSING]: "Putting your order together",
  [STATUS.SUCCESS]: "Order preview ready",
  [STATUS.ERROR]: "Something needs attention",
};

const currency = new Intl.NumberFormat("en-IN", {
  maximumFractionDigits: 2,
});

function Icon({ name, size = 20, strokeWidth = 1.8 }) {
  const paths = {
    shop: (
      <>
        <path d="M3 10h18l-1.5-6h-15L3 10Z" />
        <path d="M5 10v10h14V10M9 20v-6h6v6" />
        <path d="M3 10a3 3 0 0 0 6 0 3 3 0 0 0 6 0 3 3 0 0 0 6 0" />
      </>
    ),
    mic: (
      <>
        <rect x="9" y="2.5" width="6" height="12" rx="3" />
        <path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V22m-4 0h8" />
      </>
    ),
    stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
    spark: (
      <>
        <path d="m12 3 1.8 5.2L19 10l-5.2 1.8L12 17l-1.8-5.2L5 10l5.2-1.8L12 3Z" />
        <path d="m19 14 .9 2.1L22 17l-2.1.9L19 20l-.9-2.1L16 17l2.1-.9L19 14Z" />
      </>
    ),
    receipt: (
      <>
        <path d="M6 3h12v18l-3-2-3 2-3-2-3 2V3Z" />
        <path d="M9 8h6m-6 4h6m-6 4h3" />
      </>
    ),
    box: (
      <>
        <path d="m12 3 9 5-9 5-9-5 9-5Z" />
        <path d="M3 8v9l9 5 9-5V8m-9 5v9" />
      </>
    ),
    arrow: <path d="M5 12h14m-6-6 6 6-6 6" />,
    trash: (
      <>
        <path d="M4 7h16m-10 4v6m4-6v6M6 7l1 14h10l1-14M9 7V4h6v3" />
      </>
    ),
    check: <path d="m5 12 4 4L19 6" />,
    wifi: (
      <>
        <path d="M5 9a11 11 0 0 1 14 0m-11 4a6 6 0 0 1 8 0m-5 4a1.5 1.5 0 0 1 2 0" />
      </>
    ),
  };

  return (
    <svg
      aria-hidden="true"
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      {paths[name]}
    </svg>
  );
}

function formatPrice(value) {
  return `₹${currency.format(Number(value) || 0)}`;
}

function BackendStatus({ online }) {
  const label =
    online === null ? "Connecting" : online ? "Assistant online" : "Offline";

  return (
    <div
      className={`connection-pill ${online === false ? "is-offline" : ""}`}
      role="status"
    >
      <span className="connection-dot" />
      <span>{label}</span>
    </div>
  );
}

function VoiceAssistant({ status, onMic, backendOnline }) {
  const recording = status === STATUS.RECORDING;
  const processing = status === STATUS.PROCESSING;

  return (
    <section className={`assistant-card ${recording ? "is-listening" : ""}`}>
      <div className="assistant-card-top">
        <div className="assistant-label">
          <span className="assistant-label-icon">
            <Icon name="spark" size={17} />
          </span>
          <span>VOICE BILLING ASSISTANT</span>
        </div>
        <span className="language-tag">हिंदी <span>·</span> Hinglish</span>
      </div>

      <div className="assistant-copy">
        <p className="eyebrow-light">A quicker way to make a bill</p>
        <h1>Tell me what the customer needs.</h1>
        <p className="assistant-description">
          Speak naturally. I’ll prepare the items and total for you to review.
        </p>
      </div>

      <div className="voice-control">
        <div className={`sound-wave ${recording || processing ? "is-active" : ""}`} aria-hidden="true">
          {[14, 24, 34, 20, 42, 28, 16, 32, 22, 38, 18, 28, 14].map(
            (height, index) => (
              <span
                key={index}
                style={{ "--bar-height": `${height}px`, "--bar-index": index }}
              />
            )
          )}
        </div>
        <button
          id="mic-button"
          type="button"
          className={`mic-button ${recording ? "is-recording" : ""}`}
          onClick={onMic}
          disabled={processing || backendOnline === false}
          aria-label={recording ? "Stop recording order" : "Start recording order"}
          aria-pressed={recording}
        >
          {processing ? (
            <span className="spinner" />
          ) : (
            <Icon name={recording ? "stop" : "mic"} size={30} strokeWidth={2} />
          )}
        </button>
        <p className="voice-status" aria-live="polite">
          {STATUS_LABEL[status]}
        </p>
        <p className="voice-hint">
          {backendOnline === false
            ? "Reconnect the backend to start a voice order."
            : recording
              ? "Tap the button when you’re done speaking"
              : processing
                ? "Checking products and preparing your bill…"
                : "Tap the mic and say, “2 kilo atta aur ek Maggi”"}
        </p>
      </div>

      <div className="assistant-footnote">
        <span className="privacy-mark"><Icon name="check" size={14} /></span>
        Nothing is billed until you review and confirm
      </div>
    </section>
  );
}

function TranscriptCard({ transcript }) {
  return (
    <section className="panel transcript-card">
      <div className="panel-heading">
        <div className="panel-title-wrap">
          <span className="panel-icon"><Icon name="spark" size={18} /></span>
          <div>
            <h2>What I heard</h2>
            <p>Order transcript</p>
          </div>
        </div>
        <span className={`transcript-indicator ${transcript ? "has-transcript" : ""}`}>
          {transcript ? "TRANSCRIBED" : "WAITING"}
        </span>
      </div>
      <p className={`transcript-text ${transcript ? "" : "is-empty"}`} aria-live="polite">
        {transcript || "Your customer’s order will appear here after you speak."}
      </p>
    </section>
  );
}

function OrderCard({ order, onConfirm, onClear, confirming }) {
  const items = order?.parsed?.items ?? [];
  const total = order?.estimated_total ?? order?.parsed?.estimated_total ?? 0;
  const needsClarification =
    order?.needs_clarification ??
    order?.parsed?.needs_clarification ??
    false;

  return (
    <section className="panel order-card">
      <div className="panel-heading">
        <div className="panel-title-wrap">
          <span className="panel-icon receipt-icon"><Icon name="receipt" size={18} /></span>
          <div>
            <h2>Current bill</h2>
            <p>{order ? `${items.length} ${items.length === 1 ? "item" : "items"} · Review before billing` : "Your order preview"}</p>
          </div>
        </div>
        {order && (
          <button
            className="icon-button"
            type="button"
            onClick={onClear}
            aria-label="Clear order draft"
            title="Clear order"
          >
            <Icon name="trash" size={17} />
          </button>
        )}
      </div>

      {order?.reply && (
        <div className="inline-alert" role="status">{order.reply}</div>
      )}

      {items.length ? (
        <>
          <div className="bill-items">
            {items.map((item, index) => {
              const lineTotal = item.line_total ?? item.subtotal;
              return (
                <div className="bill-item" key={`${item.product_id ?? item.product}-${index}`}>
                  <div className="bill-item-main">
                    <span className="bill-item-name">{item.product}</span>
                    <span className="bill-item-meta">
                      {item.quantity} {item.unit}
                      {item.unit_price != null && ` · ${formatPrice(item.unit_price)} / ${item.unit}`}
                    </span>
                  </div>
                  <span className="bill-item-total">
                    {lineTotal != null ? formatPrice(lineTotal) : "—"}
                  </span>
                </div>
              );
            })}
          </div>
          <div className="bill-total">
            <span>Estimated total</span>
            <strong>{formatPrice(total)}</strong>
          </div>
          {needsClarification && (
            <p className="bill-helper warning-text">
              Please clarify the order before confirming.
            </p>
          )}
          <div className="bill-actions">
            <button
              className="confirm-button"
              type="button"
              onClick={onConfirm}
              disabled={needsClarification || confirming}
            >
              {confirming ? (
                <><span className="button-spinner" /> Saving bill…</>
              ) : (
                <>Confirm bill <Icon name="arrow" size={18} /></>
              )}
            </button>
            <p className="bill-helper">Confirmation saves this sale to your order history.</p>
          </div>
        </>
      ) : (
        <div className="empty-bill">
          <span className="empty-bill-icon"><Icon name="receipt" size={24} /></span>
          <h3>Your bill starts here</h3>
          <p>Speak an order and I’ll list each item with its price for you to check.</p>
        </div>
      )}
    </section>
  );
}

function InventoryCard({ items, loading, online }) {
  return (
    <section className="panel inventory-card">
      <div className="panel-heading">
        <div className="panel-title-wrap">
          <span className="panel-icon inventory-icon"><Icon name="box" size={18} /></span>
          <div>
            <h2>Shop shelf</h2>
            <p>Available items &amp; prices</p>
          </div>
        </div>
        <span className="item-count">{items.length} items</span>
      </div>
      {loading ? (
        <div className="inventory-loading"><span className="spinner" /> Loading shelf…</div>
      ) : items.length === 0 ? (
        <div className="inventory-empty">
          {online === false ? "Connect the backend to load your inventory." : "No inventory items found."}
        </div>
      ) : (
        <div className="inventory-grid">
          {items.map((item) => (
            <div className="shelf-item" key={item.id ?? item.name}>
              <div className="shelf-item-top">
                <span className="shelf-item-name">{item.display_name ?? item.name}</span>
                <span className={`stock-dot ${(item.stock ?? 0) <= 5 ? "low-stock" : ""}`} />
              </div>
              <div className="shelf-item-bottom">
                <span>{item.stock ?? "—"} {item.unit} in stock</span>
                <strong>{formatPrice(item.price)}</strong>
              </div>
            </div>
          ))}
        </div>
      )}
      <p className="inventory-note">Prices and stock come from your shop inventory.</p>
    </section>
  );
}

function OrderHistory({ orders, loading, onBack }) {
  const currency = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });

  if (loading) {
    return (
      <section className="panel order-history-card">
        <div className="panel-heading">
          <button className="icon-button" type="button" onClick={onBack} aria-label="Back">
            <Icon name="arrow" size={17} />
          </button>
          <div className="panel-title-wrap">
            <span className="panel-icon receipt-icon"><Icon name="receipt" size={18} /></span>
            <div>
              <h2>Order History</h2>
              <p>Loading past bills…</p>
            </div>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="panel order-history-card">
      <div className="panel-heading">
        <button className="icon-button" type="button" onClick={onBack} aria-label="Back">
          <Icon name="arrow" size={17} />
        </button>
        <div className="panel-title-wrap">
          <span className="panel-icon receipt-icon"><Icon name="receipt" size={18} /></span>
          <div>
            <h2>Order History</h2>
            <p>{orders.length} past bill{orders.length !== 1 ? "s" : ""}</p>
          </div>
        </div>
      </div>

      {orders.length === 0 ? (
        <div className="empty-bill">
          <span className="empty-bill-icon"><Icon name="receipt" size={24} /></span>
          <h3>No past orders yet</h3>
          <p>Confirmed bills will appear here.</p>
        </div>
      ) : (
        <div className="order-history-list">
          {orders.map((order) => (
            <div className="history-row" key={order.order_id}>
              <div className="history-row-main">
                <span className="history-order-id">Bill #{order.order_id}</span>
                <span className="history-date">{new Date(order.created_at).toLocaleString("en-IN")}</span>
              </div>
              <div className="history-row-items">
                {order.items.map((item) => (
                  <span key={item.product_id} className="history-item">
                    {item.product} × {item.quantity}{item.unit}
                  </span>
                ))}
              </div>
              <div className="history-row-total">
                <strong>{`₹${currency.format(order.total)}`}</strong>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

export default function App() {
  const [status, setStatus] = useState(STATUS.IDLE);
  const [transcript, setTranscript] = useState("");
  const [order, setOrder] = useState(null);
  const [error, setError] = useState("");
  const [inventory, setInventory] = useState([]);
  const [invLoading, setInvLoading] = useState(true);
  const [backendOnline, setBackendOnline] = useState(null);
  const [notice, setNotice] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [orders, setOrders] = useState([]);
  const [ordersLoading, setOrdersLoading] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [editingItemId, setEditingItemId] = useState(null);
  const [editQuantity, setEditQuantity] = useState("");

  const mediaRecorderRef = useRef(null);
  const chunksRef = useRef([]);
  const sessionIdRef = useRef(crypto.randomUUID());

  useEffect(() => {
    let active = true;

    async function loadInventory() {
      try {
        const response = await fetch(`${API_BASE}/api/inventory`);
        if (!response.ok) {
          throw new Error(`Inventory request failed (${response.status}).`);
        }
        const data = await response.json();
        if (!active) return;
        setInventory(Array.isArray(data) ? data : data.items ?? []);
        setBackendOnline(true);
      } catch {
        if (active) setBackendOnline(false);
      } finally {
        if (active) setInvLoading(false);
      }
    }

    async function fetchOrders() {
      setOrdersLoading(true);
      try {
        const response = await fetch(`${API_BASE}/api/orders?limit=50`);
        if (!response.ok) {
          throw new Error(`Orders request failed (${response.status}).`);
        }
        const data = await response.json();
        if (!active) return;
        setOrders(data.orders ?? []);
      } catch {
        // Orders may not be available yet; keep empty list.
      } finally {
        if (active) setOrdersLoading(false);
      }
    }

    loadInventory();
    fetchOrders();
    return () => {
      active = false;
      if (mediaRecorderRef.current?.state === "recording") {
        mediaRecorderRef.current.stop();
      }
    };
  }, []);

  const processAudio = useCallback(async (blob) => {
    try {
      const result = await voiceOrderPreview(blob, sessionIdRef.current);
      setTranscript(result.transcript ?? "");
      setOrder(result);
      setStatus(STATUS.SUCCESS);

      if (result.audio_base64) {
        const binary = atob(result.audio_base64);
        const bytes = Uint8Array.from(binary, (character) => character.charCodeAt(0));
        const audioBlob = new Blob([bytes], { type: "audio/mpeg" });
        const url = URL.createObjectURL(audioBlob);
        const audio = new Audio(url);
        audio.onended = () => URL.revokeObjectURL(url);
        audio.onerror = () => URL.revokeObjectURL(url);
        audio.play().catch(() => URL.revokeObjectURL(url));
      }
    } catch (requestError) {
      setError(requestError.message ?? "Could not prepare the order.");
      setStatus(STATUS.ERROR);
    }
  }, []);

  const startRecording = useCallback(async () => {
    setError("");
    setNotice("");
    setOrder(null);
    setTranscript("");
    chunksRef.current = [];

    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      setError("Voice recording is not supported in this browser. Try a current version of Chrome or Edge.");
      setStatus(STATUS.ERROR);
      return;
    }

    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeType = MediaRecorder.isTypeSupported("audio/webm;codecs=opus")
        ? "audio/webm;codecs=opus"
        : "audio/webm";
      const recorder = new MediaRecorder(stream, { mimeType });

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) chunksRef.current.push(event.data);
      };
      recorder.onerror = () => {
        stream.getTracks().forEach((track) => track.stop());
        setError("The microphone recording stopped unexpectedly. Please try again.");
        setStatus(STATUS.ERROR);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || "audio/webm" });
        if (!blob.size) {
          setError("No audio was captured. Please try speaking a little longer.");
          setStatus(STATUS.ERROR);
          return;
        }
        setStatus(STATUS.PROCESSING);
        await processAudio(blob);
      };

      mediaRecorderRef.current = recorder;
      recorder.start(200);
      setStatus(STATUS.RECORDING);
    } catch {
      stream?.getTracks().forEach((track) => track.stop());
      setError("Microphone access is unavailable. Allow microphone permission and try again.");
      setStatus(STATUS.ERROR);
    }
  }, [processAudio]);

  const stopRecording = () => {
    if (mediaRecorderRef.current?.state === "recording") {
      mediaRecorderRef.current.stop();
      setStatus(STATUS.PROCESSING);
    }
  };

  const handleMic = () => {
    if (status === STATUS.RECORDING) {
      stopRecording();
    } else {
      startRecording();
    }
  };

  const handleConfirm = async () => {
    if (!order || confirming) return;
    setError("");
    setConfirming(true);
    try {
      const response = await fetch(`${API_BASE}/api/orders/confirm`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: order.session_id }),
      });
      const result = await response.json();
      if (!response.ok) {
        throw new Error(result.detail ?? `Order confirmation failed (${response.status}).`);
      }

      setNotice(`Bill #${result.order_id} saved successfully.`);
      setOrder(null);
      setTranscript("");
      setStatus(STATUS.IDLE);
      sessionIdRef.current = crypto.randomUUID();
      fetchOrders();

      try {
        await speak(`ऑर्डर कन्फर्म हो गया। कुल बिल ${result.total} रुपये है।`, "hi-IN");
      } catch {
        setNotice(`Bill #${result.order_id} is saved. Voice confirmation was unavailable.`);
      }
    } catch (confirmationError) {
      setError(confirmationError.message ?? "Order confirmation failed.");
    } finally {
      setConfirming(false);
    }
  };

  const handleClear = () => {
    setOrder(null);
    setTranscript("");
    setStatus(STATUS.IDLE);
    setError("");
    setNotice("");
    sessionIdRef.current = crypto.randomUUID();
  };

  return (
    <div className="app-shell">
      {showHistory ? (
        <OrderHistory
          orders={orders}
          loading={ordersLoading}
          onBack={() => setShowHistory(false)}
        />
      ) : (
        <>
          <header className="topbar">
            <a className="brand" href="/" aria-label="Kirana VoiceDesk home">
              <span className="brand-mark"><Icon name="shop" size={23} /></span>
              <span className="brand-copy">
                <strong>Kirana<span>VoiceDesk</span></strong>
                <small>Your friendly billing assistant</small>
              </span>
            </a>
            <div className="topbar-right">
              <span className="counter-label">SHOP COUNTER <span>·</span> VOICE BILLING</span>
              <BackendStatus online={backendOnline} />
              <button
                className="icon-button"
                type="button"
                onClick={() => setShowHistory(true)}
                aria-label="View order history"
              >
                <Icon name="receipt" size={17} />
              </button>
            </div>
          </header>

          <main className="dashboard">
        <div className="welcome-row">
          <div>
            <p className="eyebrow">YOUR DIGITAL SHOP ASSISTANT</p>
            <h1 className="welcome-title">Namaste, let’s make a bill.</h1>
          </div>
          <div className="welcome-note">
            <span className="welcome-spark"><Icon name="spark" size={17} /></span>
            <span>Simple billing, just say it.</span>
          </div>
        </div>

        <div className="dashboard-grid">
          <div className="left-column">
            <VoiceAssistant
              status={status}
              onMic={handleMic}
              backendOnline={backendOnline}
            />
            <TranscriptCard transcript={transcript} />
            {(error || notice) && (
              <div className={`toast-message ${error ? "toast-error" : "toast-success"}`} role={error ? "alert" : "status"}>
                <span className="toast-icon"><Icon name={error ? "spark" : "check"} size={17} /></span>
                <span>{error || notice}</span>
                {error && (
                  <>
                    <button type="button" onClick={() => { setError(""); setStatus(STATUS.IDLE); }} aria-label="Dismiss error">
                      ×
                    </button>
                    <button type="button" onClick={() => { setError(""); setStatus(STATUS.IDLE); handleMic(); }} aria-label="Retry voice order">
                      Try again
                    </button>
                  </>
                )}
              </div>
            )}
          </div>

          <aside className="right-column">
            <OrderCard
              order={order}
              onConfirm={handleConfirm}
              onClear={handleClear}
              confirming={confirming}
            />
            <InventoryCard
              items={inventory}
              loading={invLoading}
              online={backendOnline}
            />
          </aside>
        </div>

        <footer className="page-footer">
          <span>Made for the everyday kirana counter</span>
          <span className="footer-divider">·</span>
          <span>Hindi &amp; Hinglish voice support</span>
        </footer>
      </main>
        </>
      )}
    </div>
  );
}
