// Live camera video through Home Assistant's own WebRTC (camera/webrtc/offer): works for every logged-in user, the
// browser never sees a camera address or login. Used by the Intercom card and the full-screen camera viewer.
//   const s = await startLive(hass, "camera.x", videoEl, { mic, onPlaying, onFail, onAnswer })
//   s.stop()
// onFail(reason) is called once when the video does not start (no WebRTC in this HA, camera off, timeout), so the
// caller can fall back to pictures. onAnswer(takesAudio) tells whether the camera side accepts our microphone.

const TIMEOUT_MS = 15000;

/** The other side accepts our audio (talk) when its answer receives audio. */
export function answerTakesAudio(sdp) {
  const audio = String(sdp || "").split(/\r?\nm=/).find((s) => s.startsWith("audio"));
  return !!audio && !/a=(sendonly|inactive)/.test(audio) && !/^audio 0 /.test(audio);
}

export async function startLive(hass, entityId, video, { mic = null, onPlaying, onFail, onAnswer, timeoutMs = TIMEOUT_MS } = {}) {
  let done = false;
  let unsub = null;
  let timer = null;
  let pc = null;
  const session = {
    stop() {
      if (done) return;
      done = true;
      clearTimeout(timer);
      if (unsub) { try { unsub(); } catch (e) { /* gone */ } }
      if (pc) { try { pc.close(); } catch (e) { /* closed */ } }
      try { video.srcObject = null; } catch (e) { /* ignore */ }
    },
  };
  const fail = (reason) => {
    if (done) return;
    session.stop();
    if (onFail) onFail(reason);
  };
  let cfg = {};
  try {
    cfg = (await hass.callWS({ type: "camera/webrtc/get_client_config", entity_id: entityId })) || {};
  } catch (e) { /* older HA: defaults */ }
  if (done) return session;
  try {
    pc = new RTCPeerConnection((cfg && cfg.configuration) || {});
  } catch (e) {
    fail(e && e.message);
    return session;
  }
  pc.addTransceiver("video", { direction: "recvonly" });
  if (mic) {
    const tr = pc.addTransceiver("audio", { direction: "sendrecv" });
    await tr.sender.replaceTrack(mic.getAudioTracks()[0]);
  } else {
    pc.addTransceiver("audio", { direction: "recvonly" });
  }
  if (cfg && cfg.dataChannel) pc.createDataChannel(cfg.dataChannel);
  const media = new MediaStream();
  pc.ontrack = (e) => {
    media.addTrack(e.track);
    video.srcObject = media;
  };
  video.onplaying = () => {
    clearTimeout(timer);
    if (!done && onPlaying) onPlaying();
  };
  pc.onconnectionstatechange = () => {
    if (["failed", "closed"].includes(pc.connectionState)) fail(pc.connectionState);
  };
  let sid = null;
  const queued = [];
  const send = (c) => hass.callWS({ type: "camera/webrtc/candidate", entity_id: entityId, session_id: sid, candidate: c }).catch(() => {});
  pc.onicecandidate = (e) => {
    if (!e.candidate || done) return;
    const c = { candidate: e.candidate.candidate, sdpMid: e.candidate.sdpMid, sdpMLineIndex: e.candidate.sdpMLineIndex };
    if (sid) send(c); else queued.push(c);
  };
  timer = setTimeout(() => { if (!video.srcObject || video.readyState < 2) fail("timeout"); }, timeoutMs);
  try {
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    unsub = await hass.connection.subscribeMessage(async (msg) => {
      if (done) return;
      if (msg.type === "session") {
        sid = msg.session_id;
        queued.splice(0).forEach(send);
      } else if (msg.type === "answer") {
        await pc.setRemoteDescription({ type: "answer", sdp: msg.answer });
        if (onAnswer) onAnswer(answerTakesAudio(msg.answer));
      } else if (msg.type === "candidate" && msg.candidate) {
        try {
          await pc.addIceCandidate(typeof msg.candidate === "string" ? { candidate: msg.candidate, sdpMid: "0" } : msg.candidate);
        } catch (e) { /* late candidate */ }
      } else if (msg.type === "error") {
        fail(msg.message);
      }
    }, { type: "camera/webrtc/offer", entity_id: entityId, offer: offer.sdp });
    if (done && unsub) { try { unsub(); } catch (e) { /* gone */ } }
  } catch (e) {
    fail(e && e.message);
  }
  return session;
}

/** HA's MJPEG proxy for any camera (signed like its picture) - the fallback when WebRTC does not start. */
export function mjpegUrl(stateObj) {
  const pic = stateObj && stateObj.attributes && stateObj.attributes.entity_picture;
  if (!pic || pic.startsWith("data:")) return null;
  return pic.replace("/api/camera_proxy/", "/api/camera_proxy_stream/");
}
