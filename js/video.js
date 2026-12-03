/* 실제 영상 파일 생성 — 브라우저 Canvas + MediaRecorder (서버 없음)
   세로 1080×1920 / 가로 1920×1080, 자막·장면 카드 + 잔잔한 배경음(WebAudio)을 담아 webm(또는 mp4)로 만듭니다.
   음성 나레이션은 브라우저가 녹음할 수 없어 타입캐스트 등으로 입히도록 안내합니다. */

function parseRange(t) {
  const m = /(\d+):(\d+)\s*[-~]\s*(\d+):(\d+)/.exec(String(t || ''));
  if (!m) return null;
  const a = Number(m[1]) * 60 + Number(m[2]);
  const b = Number(m[3]) * 60 + Number(m[4]);
  return b > a ? b - a : null;
}

export function sceneDurations(scenes, fallback = 6) {
  const list = (scenes || []).map((s) => parseRange(s.time) || fallback);
  const total = list.reduce((a, b) => a + b, 0);
  return { list, total };
}

function pickMime() {
  const cands = [
    'video/mp4;codecs=h264,aac',
    'video/mp4',
    'video/webm;codecs=vp9,opus',
    'video/webm;codecs=vp8,opus',
    'video/webm'
  ];
  if (typeof MediaRecorder === 'undefined') return '';
  return cands.find((t) => {
    try { return MediaRecorder.isTypeSupported(t); } catch (_) { return false; }
  }) || '';
}

export function videoSupport() {
  const hasCanvas = !!document.createElement('canvas').captureStream;
  const mime = pickMime();
  return { ok: hasCanvas && !!mime, mime };
}

function roundRect(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

function wrap(ctx, text, maxWidth) {
  const out = [];
  const raw = String(text || '').replace(/\s+/g, ' ').trim();
  if (!raw) return out;
  let line = '';
  const flush = () => { if (line.trim()) out.push(line.trim()); line = ''; };
  for (const word of raw.split(' ')) {
    const test = line ? `${line} ${word}` : word;
    if (ctx.measureText(test).width <= maxWidth) { line = test; continue; }
    flush();
    if (ctx.measureText(word).width > maxWidth) {
      let buf = '';
      for (const ch of word) {
        if (buf && ctx.measureText(buf + ch).width > maxWidth) { out.push(buf); buf = ch; }
        else buf += ch;
      }
      line = buf;
    } else {
      line = word;
    }
  }
  flush();
  return out;
}

function hexToRgb(hex) {
  const m = /^#?([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i.exec(String(hex || '').trim());
  if (!m) return { r: 96, g: 120, b: 255 };
  return { r: parseInt(m[1], 16), g: parseInt(m[2], 16), b: parseInt(m[3], 16) };
}

/**
 * scenes: [{ time:'0:00-0:07', visual, narration }]
 * channel: { name, emoji, color }
 * ratio: '9:16' | '16:9'
 */
export async function renderChannelVideo({
  scenes = [], title = '', channel = {}, ratio = '9:16', onProgress, stopSignal
}) {
  const support = videoSupport();
  if (!support.ok) {
    throw new Error('이 브라우저는 영상 녹화(MediaRecorder)를 지원하지 않습니다. Chrome·Edge·삼성 인터넷 최신 버전에서 열어 주세요.');
  }
  const vertical = ratio !== '16:9';
  const W = vertical ? 1080 : 1920;
  const H = vertical ? 1920 : 1080;
  const canvas = document.createElement('canvas');
  canvas.width = W;
  canvas.height = H;
  const ctx = canvas.getContext('2d');

  const { list, total } = sceneDurations(scenes, 7);
  const caps = total > 90 ? 90 / total : 1;
  const durations = list.map((d) => d * caps);
  const totalDur = durations.reduce((a, b) => a + b, 0);

  const base = hexToRgb(channel.color);
  const dark = `rgb(${Math.round(base.r * 0.18)},${Math.round(base.g * 0.18)},${Math.round(base.b * 0.22)})`;
  const mid = `rgb(${Math.round(base.r * 0.55)},${Math.round(base.g * 0.5)},${Math.round(base.b * 0.75)})`;

  const pad = vertical ? 92 : 120;
  const titleFont = vertical ? 76 : 72;
  const narFont = vertical ? 62 : 54;

  function drawFrame(t) {
    // 어느 장면인지
    let acc = 0;
    let idx = 0;
    for (let i = 0; i < durations.length; i++) {
      if (t < acc + durations[i] || i === durations.length - 1) { idx = i; break; }
      acc += durations[i];
    }
    const local = Math.max(0, t - acc);
    const scene = scenes[idx] || { narration: title, visual: '' };
    const p = Math.min(1, local / Math.max(0.1, durations[idx]));

    // 배경
    const g = ctx.createLinearGradient(0, 0, W, H);
    g.addColorStop(0, dark);
    g.addColorStop(0.55, `rgb(${Math.round(base.r * 0.34)},${Math.round(base.g * 0.3)},${Math.round(base.b * 0.46)})`);
    g.addColorStop(1, '#05070f');
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, W, H);

    // 움직이는 빛망울
    for (let i = 0; i < 5; i++) {
      const cx = (W * (0.15 + 0.18 * i) + Math.sin(t * 0.25 + i) * 60) % W;
      const cy = H * (0.22 + 0.14 * ((i * 3) % 5)) + Math.cos(t * 0.2 + i) * 40;
      const rad = (vertical ? 320 : 260) * (0.6 + 0.35 * Math.sin(t * 0.4 + i));
      const rg = ctx.createRadialGradient(cx, cy, 0, cx, cy, Math.max(10, rad));
      rg.addColorStop(0, `rgba(${base.r},${base.g},${base.b},0.26)`);
      rg.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = rg;
      ctx.beginPath();
      ctx.arc(cx, cy, Math.max(10, rad), 0, Math.PI * 2);
      ctx.fill();
    }

    // 상단 채널 배지
    ctx.textBaseline = 'middle';
    const badgeY = vertical ? 150 : 110;
    const emoji = channel.emoji || '🎬';
    const badgeText = `${emoji}  ${channel.name || '채널'}`;
    ctx.font = `700 ${vertical ? 40 : 34}px -apple-system, "Malgun Gothic", "Noto Sans KR", sans-serif`;
    const bw = ctx.measureText(badgeText).width + 56;
    ctx.fillStyle = 'rgba(255,255,255,0.12)';
    roundRect(ctx, pad, badgeY - 44, bw, 88, 44);
    ctx.fill();
    ctx.fillStyle = '#ffffff';
    ctx.fillText(badgeText, pad + 28, badgeY + 2);

    // 제목
    ctx.fillStyle = 'rgba(255,255,255,0.94)';
    ctx.font = `800 ${titleFont}px -apple-system, "Malgun Gothic", "Noto Sans KR", sans-serif`;
    let y = vertical ? 330 : 250;
    const titleLines = wrap(ctx, title, W - pad * 2).slice(0, 3);
    for (const line of titleLines) {
      ctx.fillText(line, pad, y);
      y += titleFont * 1.2;
    }

    // 장면 라벨
    ctx.font = `700 ${vertical ? 34 : 30}px -apple-system, "Malgun Gothic", sans-serif`;
    ctx.fillStyle = `rgba(${Math.min(255, base.r + 90)},${Math.min(255, base.g + 90)},${Math.min(255, base.b + 90)},0.95)`;
    if (scene.visual) {
      const v = wrap(ctx, `🎞 ${scene.visual}`, W - pad * 2).slice(0, 1)[0];
      ctx.fillText(v, pad, y + (vertical ? 40 : 30));
    }

    // 자막 카드
    const cardTop = vertical ? 960 : 560;
    const cardH = vertical ? 560 : 330;
    ctx.fillStyle = 'rgba(6,10,20,0.55)';
    roundRect(ctx, pad, cardTop, W - pad * 2, cardH, 44);
    ctx.fill();
    ctx.strokeStyle = `rgba(${base.r},${base.g},${base.b},0.45)`;
    ctx.lineWidth = 3;
    roundRect(ctx, pad, cardTop, W - pad * 2, cardH, 44);
    ctx.stroke();

    ctx.font = `800 ${narFont}px -apple-system, "Malgun Gothic", "Noto Sans KR", sans-serif`;
    ctx.fillStyle = '#ffffff';
    const lines = wrap(ctx, scene.narration || '', W - pad * 2 - 90).slice(0, vertical ? 5 : 3);
    const lineH = narFont * 1.45;
    let ty = cardTop + cardH / 2 - ((lines.length - 1) * lineH) / 2;
    ctx.textAlign = 'left';
    for (const line of lines) {
      ctx.fillText(line, pad + 45, ty);
      ty += lineH;
    }

    // 진행 바
    const barY = H - (vertical ? 150 : 90);
    ctx.fillStyle = 'rgba(255,255,255,0.18)';
    roundRect(ctx, pad, barY, W - pad * 2, 10, 5);
    ctx.fill();
    ctx.fillStyle = '#ffffff';
    roundRect(ctx, pad, barY, (W - pad * 2) * Math.min(1, t / totalDur), 10, 5);
    ctx.fill();

    // 장면 번호 + 시간
    ctx.font = `700 ${vertical ? 30 : 26}px -apple-system, sans-serif`;
    ctx.fillStyle = 'rgba(255,255,255,0.6)';
    ctx.fillText(`${idx + 1} / ${scenes.length}`, pad, barY - 40);
    ctx.textAlign = 'right';
    ctx.fillText(`${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, '0')}`, W - pad, barY - 40);
    ctx.textAlign = 'left';

    // 워터마크
    ctx.font = `600 ${vertical ? 26 : 22}px -apple-system, sans-serif`;
    ctx.fillStyle = 'rgba(255,255,255,0.35)';
    ctx.fillText('AI 비서실 · 자동 생성 미리보기', pad, H - (vertical ? 90 : 45));
  }

  // 배경음 (아주 낮은 볼륨의 앰비언트 패드)
  let audioCtx = null;
  let dest = null;
  let osc = [];
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (AC) {
      audioCtx = new AC();
      if (audioCtx.state === 'suspended') { try { await audioCtx.resume(); } catch (_) { /* noop */ } }
      dest = audioCtx.createMediaStreamDestination();
      const gain = audioCtx.createGain();
      gain.gain.value = 0.05;
      const filter = audioCtx.createBiquadFilter();
      filter.type = 'lowpass';
      filter.frequency.value = 900;
      [174, 261, 392].forEach((f, i) => {
        const o = audioCtx.createOscillator();
        o.type = i === 0 ? 'sine' : 'triangle';
        o.frequency.value = f;
        const og = audioCtx.createGain();
        og.gain.value = i === 0 ? 0.5 : 0.18;
        o.connect(og); og.connect(filter);
        o.start();
        osc.push(o);
      });
      filter.connect(gain);
      gain.connect(dest);
      gain.connect(audioCtx.destination);
    }
  } catch (e) {
    console.warn('배경음 생성 실패 — 무음으로 진행합니다', e);
  }

  const stream = canvas.captureStream(30);
  if (dest) dest.stream.getAudioTracks().forEach((tr) => stream.addTrack(tr));

  const mime = support.mime;
  const rec = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: vertical ? 4500000 : 5000000 });
  const chunks = [];
  rec.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };

  drawFrame(0);
  const stopped = new Promise((resolve) => { rec.onstop = resolve; });
  rec.start(500);

  const start = performance.now();
  await new Promise((resolve) => {
    function tick() {
      const t = (performance.now() - start) / 1000;
      if (stopSignal?.stopped || t >= totalDur) {
        drawFrame(Math.min(t, totalDur));
        resolve();
        return;
      }
      drawFrame(t);
      if (onProgress) onProgress(t, totalDur);
      requestAnimationFrame(tick);
    }
    requestAnimationFrame(tick);
  });

  try { rec.stop(); } catch (_) { /* noop */ }
  await stopped;
  osc.forEach((o) => { try { o.stop(); } catch (_) { /* noop */ } });
  try { audioCtx?.close(); } catch (_) { /* noop */ }
  stream.getTracks().forEach((tr) => tr.stop());

  const blob = new Blob(chunks, { type: mime.split(';')[0] });
  const ext = mime.includes('mp4') ? 'mp4' : 'webm';
  return { blob, url: URL.createObjectURL(blob), mime: mime.split(';')[0], ext, duration: totalDur, size: blob.size };
}

/** 결과 영상 파일명 (채널명·제목·날짜) */
export function videoFileName(channel, title, ext) {
  const d = new Date();
  const day = `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, '0')}${String(d.getDate()).padStart(2, '0')}`;
  const safe = String(title || '영상').replace(/[\\/:*?"<>|#]/g, '').replace(/\s+/g, ' ').trim().slice(0, 40);
  return `${channel?.name || '채널'}_${safe}_${day}.${ext || 'webm'}`;
}
