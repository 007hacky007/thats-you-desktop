// Details of a failed connection, shown in the popup so that players can send them with a bug
// report. Nothing leaves the phone by itself, and the secrets of the QR code are never included.

const UNKNOWN = 'unknown';
const LOG_LINES = 60;
const PERMISSIONS = ['local-network', 'local-network-access']; // the name depends on the browser version

const shown = (v) => (v === null || v === undefined || v === '' ? UNKNOWN : String(v));

// Records how far one RTCPeerConnection gets. poll() reads the browser's counters, which are gone
// once the connection is closed, so the transport calls it while it waits.
export function watchPeer(pc, { now = () => Date.now() } = {}) {
  const start = now();
  const steps = [];
  let last = '';
  const seen = { sent: null, answered: null, local: null };
  return {
    step(name) {
      if (name === last) return;
      last = name;
      steps.push(name + ' ' + ((now() - start) / 1000).toFixed(1));
      if (steps.length > 20) steps.shift();
    },
    async poll() {
      try {
        const stats = await pc.getStats();
        let sent = null;
        let answered = null;
        const local = [];
        stats.forEach((s) => {
          if (s.type === 'candidate-pair') {
            if (Number.isFinite(s.requestsSent)) sent = (sent || 0) + s.requestsSent;
            if (Number.isFinite(s.responsesReceived)) answered = (answered || 0) + s.responsesReceived;
          } else if (s.type === 'local-candidate') {
            local.push([s.candidateType, s.protocol, s.networkType].filter(Boolean).join(' '));
          }
        });
        Object.assign(seen, { sent, answered, local });
      } catch {
        // no counters in this browser
      }
    },
    info: () => ({
      ice: pc.iceConnectionState, dtls: pc.connectionState, gathering: pc.iceGatheringState, steps: steps.slice(), ...seen,
    }),
  };
}

// failure: { params, mode, cause, reason, ms, info } (game.failure)
export function failureLines({ params, mode, cause, reason, ms, info }) {
  const i = info || {};
  return [
    `game ${params.h}:${params.p}`,
    `${mode === 'first' ? 'join' : mode}: ${cause}${reason === undefined ? '' : ' ' + reason} after ${(ms / 1000).toFixed(1)} s`,
    `ice ${shown(i.ice)}, connection ${shown(i.dtls)}, gathering ${shown(i.gathering)}`,
    `checks: ${shown(i.sent)} sent, ${shown(i.answered)} answered`,
    `candidates: ${i.local ? i.local.join('; ') || 'none' : UNKNOWN}`,
    `steps: ${(i.steps && i.steps.join(', ')) || UNKNOWN}`,
  ];
}

// A browser that never answers must not hold back the rest.
function within(ms, promise) {
  let timer;
  const late = new Promise((resolve) => { timer = setTimeout(() => resolve(null), ms); });
  return Promise.race([Promise.resolve(promise).catch(() => null), late]).finally(() => clearTimeout(timer));
}

const attempt = async (fn) => fn();

// The browser, the phone and its network, read when the details are shown.
export async function describePhone(nav = globalThis.navigator || {}, ms = 1000) {
  const [hints, brave, ...states] = await Promise.all([
    within(ms, attempt(() => nav.userAgentData.getHighEntropyValues(['platformVersion', 'model', 'fullVersionList']))),
    within(ms, attempt(() => nav.brave.isBrave())),
    ...PERMISSIONS.map((name) => within(ms, attempt(() => nav.permissions.query({ name })))),
  ]);
  const lines = [];
  if (hints) {
    const brands = (hints.fullVersionList || []).filter((b) => !/not.?a.?brand/i.test(b.brand));
    const browser = brands.find((b) => b.brand !== 'Chromium') || brands[0];
    lines.push([
      browser ? `${browser.brand} ${browser.version}` : 'browser ' + UNKNOWN,
      `${shown(hints.platform)} ${shown(hints.platformVersion)}`,
      hints.model,
    ].filter(Boolean).join(', '));
  } else {
    lines.push(shown(nav.userAgent));
  }
  if (brave && !/brave/i.test(lines[0])) lines[0] += ' (Brave)';
  const type = nav.connection && nav.connection.type;
  lines.push(`network ${shown(type)}${nav.onLine === false ? ', offline' : ''}`);
  lines.push('permission: ' + (PERMISSIONS.map((name, i) => states[i] && `${name} ${states[i].state}`).filter(Boolean).join(', ') || UNKNOWN));
  return lines;
}

// The text to copy: the lines on the screen and the end of the page's log.
export function reportText(lines, entries, params) {
  const log = entries.slice(-LOG_LINES).map((e) => `${new Date(e.t).toISOString().slice(11, 23)} ${e.level} ${e.msg}`);
  let text = [...lines, '', ...log].join('\n');
  for (const key of ['w', 't', 'f', 'u']) {
    if (params && params[key]) text = text.split(params[key]).join('***');
  }
  return text;
}
