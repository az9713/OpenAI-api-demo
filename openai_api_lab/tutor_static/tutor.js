"use strict";

const start = document.querySelector("#start");
const stop = document.querySelector("#stop");
const statusText = document.querySelector("#status");
const output = document.querySelector("#transcript");
const audio = document.querySelector("#audio");
const save = document.querySelector("#save");
const access = document.querySelector('meta[name="lab-access"]').content;
const post = (url, data) => fetch(url, {
  method: "POST",
  headers: { "Content-Type": "application/json", "X-Lab-Access": access },
  body: JSON.stringify(data), keepalive: url === "/end",
});
let active = null;
let events = [];

function record(kind, values = {}) {
  events.push({ kind, at: new Date().toISOString(), ...values });
  save.disabled = false;
}

async function endLesson(message = "Lesson ended.") {
  const lesson = active;
  if (!lesson) return;
  active = null;
  clearTimeout(lesson.timer);
  lesson.stream?.getTracks().forEach((track) => track.stop());
  lesson.peer?.close();
  audio.srcObject = null;
  if (lesson.token) await post("/end", { token: lesson.token }).catch(() => {});
  record("closed");
  statusText.textContent = message;
  start.disabled = false;
  stop.disabled = true;
}

async function delegate(lesson, id) {
  if (lesson.delegations.has(id)) return;
  lesson.delegations.add(id);
  // Transcript and delegation events use the same channel. Allow nearby transcript deltas to arrive.
  await new Promise((resolve) => setTimeout(resolve, 280));
  if (lesson !== active || lesson.channel.readyState !== "open") return;
  const transcript = lesson.userSpeech.slice(-3000).trim();
  let content = "Ask the learner to repeat the speed as a fraction of c.";
  if (transcript) {
    try {
      const response = await post("/solve", { token: lesson.token, transcript });
      const data = await response.json();
      content = data.result || content;
    } catch {
      content = "The symbolic calculation backend is unavailable.";
    }
  }
  record("delegation_result", { id, content });
  if (lesson === active && lesson.channel.readyState === "open") {
    lesson.channel.send(JSON.stringify({
      type: "session.commentary.append", event_id: crypto.randomUUID(), delegation_id: id, content,
    }));
  }
}

start.onclick = async () => {
  const lesson = { delegations: new Set(), userSpeech: "", lastSpeaker: "" };
  active = lesson;
  start.disabled = true;
  stop.disabled = false;
  output.textContent = "";
  events = [];
  try {
    statusText.textContent = "Connecting microphone…";
    lesson.stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    if (active !== lesson) {
      lesson.stream.getTracks().forEach((track) => track.stop());
      return;
    }
    const peer = new RTCPeerConnection();
    lesson.peer = peer;
    peer.ontrack = (event) => { audio.srcObject = event.streams[0] || new MediaStream([event.track]); };
    peer.onconnectionstatechange = () => {
      if (active === lesson && peer.connectionState === "failed") endLesson("The audio connection failed.");
    };
    lesson.stream.getTracks().forEach((track) => peer.addTrack(track, lesson.stream));
    const channel = peer.createDataChannel("oai-events");
    lesson.channel = channel;
    channel.onmessage = ({ data }) => {
      if (active !== lesson) return;
      let event;
      try { event = JSON.parse(data); } catch { return; }
      if (event.type === "session.started") {
        record("started");
        statusText.textContent = "Connected. Ask a question about time dilation.";
      }
      if (["session.input_transcript.delta", "session.output_transcript.delta"].includes(event.type)) {
        const speaker = event.type.includes("input") ? "You" : "Tutor";
        if (speaker === "You") {
          const separator = lesson.lastSpeaker === "You" ? "" : "\n";
          lesson.userSpeech = (lesson.userSpeech + separator + event.delta).slice(-3200);
        }
        const heading = lesson.lastSpeaker === speaker ? "" : "\n" + speaker + " · ";
        lesson.lastSpeaker = speaker;
        output.textContent += heading + event.delta;
        output.scrollTop = output.scrollHeight;
        record("transcript", { speaker, delta: event.delta, audio_start_ms: event.start_ms, audio_end_ms: event.end_ms });
      }
      if (event.type === "session.delegation.created" && event.delegation?.target === "client") {
        record("delegation_started", { id: event.delegation.id });
        delegate(lesson, event.delegation.id);
      }
      if (event.type === "error") record("provider_error", { code: event.error?.code });
    };
    await peer.setLocalDescription(await peer.createOffer());
    const response = await post("/session", { sdp: peer.localDescription.sdp });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not connect.");
    lesson.token = data.token;
    if (active !== lesson) {
      await post("/end", { token: data.token });
      return;
    }
    await peer.setRemoteDescription({ type: "answer", sdp: data.sdp });
    lesson.timer = setTimeout(() => endLesson("Time limit reached."), data.maximum_seconds * 1000);
  } catch (error) {
    if (active === lesson) await endLesson(error.message);
  }
};
stop.onclick = () => endLesson();
addEventListener("pagehide", () => {
  if (active?.token) post("/end", { token: active.token }).catch(() => {});
});
save.onclick = () => {
  const url = URL.createObjectURL(new Blob([JSON.stringify(events, null, 2)], { type: "application/json" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = "time-dilation-session.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
