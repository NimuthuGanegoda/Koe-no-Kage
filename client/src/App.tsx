import React, { lazy, Suspense, useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Mic,
  Send,
  Volume2,
  VolumeX,
  Sparkles,
  Moon,
  MonitorUp,
  MonitorX,
  Trash2,
  Square,
  Cpu,
} from 'lucide-react';
import type { VrmState } from './components/VrmViewer';

const API_BASE = import.meta.env.VITE_API_BASE || '';
const STORAGE_KEY = 'kage-chat-history';
const VrmViewer = lazy(() => import('./components/VrmViewer'));

const WAVE_WEIGHTS = [0.42, 0.72, 0.95, 0.62, 1.0, 0.84, 0.56, 0.92, 0.68, 0.45];

const STARTER_PROMPTS = [
  'What is on the agenda tonight?',
  'Review my current screen and give me your honest critique.',
  'Check the time and keep me focused.',
];

interface Message {
  role: 'user' | 'assistant' | 'system';
  content: string;
}

interface BrowserRecognitionResult {
  isFinal: boolean;
  0: { transcript: string };
}

interface BrowserRecognitionEvent {
  resultIndex: number;
  results: ArrayLike<BrowserRecognitionResult>;
}

interface BrowserRecognitionLike {
  lang: string;
  interimResults: boolean;
  onresult: ((event: BrowserRecognitionEvent) => void) | null;
  onerror: ((event: { error: string }) => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}

interface BrowserRecognitionWindow extends Window {
  SpeechRecognition?: new () => BrowserRecognitionLike;
  webkitSpeechRecognition?: new () => BrowserRecognitionLike;
}

interface Settings {
  brand?: string;
  companion_name?: string;
  provider: string;
  model: string | null;
  available_providers: string[];
  supports_vision: boolean;
  asr_enabled: boolean;
}

const KageEmblemSVG: React.FC<{ active: boolean }> = ({ active }) => (
  <svg viewBox="0 0 240 240" className="kage-emblem" aria-label="Koe-no-Kage Crest">
    <defs>
      <radialGradient id="kage-core" cx="50%" cy="42%" r="58%">
        <stop offset="0%" stopColor="#2a172c" />
        <stop offset="65%" stopColor="#120e1a" />
        <stop offset="100%" stopColor="#09090d" />
      </radialGradient>
      <linearGradient id="kage-stroke" x1="0%" y1="0%" x2="100%" y2="100%">
        <stop offset="0%" stopColor="#f59cb4" />
        <stop offset="50%" stopColor="#e04f7b" />
        <stop offset="100%" stopColor="#d6b26e" />
      </linearGradient>
    </defs>

    <circle cx="120" cy="120" r="108" fill="url(#kage-core)" />
    <circle
      cx="120"
      cy="120"
      r="96"
      fill="none"
      stroke="url(#kage-stroke)"
      strokeWidth="1.2"
      strokeOpacity={active ? '0.85' : '0.42'}
      strokeDasharray="6 6"
    />
    <circle
      cx="120"
      cy="120"
      r="82"
      fill="none"
      stroke="#d6b26e"
      strokeWidth="0.9"
      strokeOpacity="0.3"
    />

    {/* Crescent shadow halo */}
    <path
      d="M150 64 A54 54 0 1 0 150 176 A44 44 0 1 1 150 64 Z"
      fill="#e04f7b"
      fillOpacity="0.12"
    />

    {/* Stylized kitsune mask silhouette */}
    <path
      d="M72 140 L84 62 L114 96 L120 92 L126 96 L156 62 L168 140 L120 176 Z"
      fill="#15101e"
      stroke="url(#kage-stroke)"
      strokeWidth="3"
      strokeLinejoin="round"
    />

    {/* Inner ear markings */}
    <path d="M87 82 L94 102 L105 97 Z" fill="#e04f7b" fillOpacity="0.45" />
    <path d="M153 82 L146 102 L135 97 Z" fill="#e04f7b" fillOpacity="0.45" />

    {/* Kitsune brow & sly eyes */}
    <path
      d="M92 124 Q103 116 112 124"
      fill="none"
      stroke="#f7b3c6"
      strokeWidth="3.2"
      strokeLinecap="round"
    />
    <path
      d="M128 124 Q137 116 148 124"
      fill="none"
      stroke="#f7b3c6"
      strokeWidth="3.2"
      strokeLinecap="round"
    />

    {/* Shrine forehead diamond & cheek marks */}
    <polygon points="120,104 125,112 120,120 115,112" fill="#d6b26e" />
    <path d="M84 136 L98 139" stroke="#e04f7b" strokeWidth="2.2" strokeLinecap="round" />
    <path d="M156 136 L142 139" stroke="#e04f7b" strokeWidth="2.2" strokeLinecap="round" />

    {/* Subtle smirk */}
    <path
      d="M108 148 Q120 157 132 148"
      fill="none"
      stroke="#d6b26e"
      strokeWidth="2.4"
      strokeLinecap="round"
    />
  </svg>
);

const App: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? '[]');
      if (!Array.isArray(saved)) return [];
      return saved
        .filter(
          (message): message is Message =>
            Boolean(message) &&
            (message.role === 'user' || message.role === 'assistant') &&
            typeof message.content === 'string'
        )
        .slice(-100);
    } catch (error) {
      console.warn('Could not restore saved chat history:', error);
      return [];
    }
  });

  const [inputText, setInputText] = useState('');
  const [isRecording, setIsRecording] = useState(false);
  const [status, setStatus] = useState('Awaiting your call');
  const [isThinking, setIsThinking] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);
  const [isMuted, setIsMuted] = useState(false);
  const [vrmState, setVrmState] = useState<VrmState | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [switchingProvider, setSwitchingProvider] = useState(false);
  const [isSharingScreen, setIsSharingScreen] = useState(false);

  const companionName = settings?.companion_name || 'Miko';

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const screenStreamRef = useRef<MediaStream | null>(null);
  const speechRecognitionRef = useRef<BrowserRecognitionLike | null>(null);
  const speechTranscriptRef = useRef('');
  const speechErrorRef = useRef(false);
  const voicePressActiveRef = useRef(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  if (audioRef.current === null) {
    audioRef.current = new Audio();
  }

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, isThinking]);

  useEffect(() => {
    try {
      localStorage.setItem(
        STORAGE_KEY,
        JSON.stringify(messages.filter((m) => m.role !== 'system').slice(-100))
      );
    } catch (error) {
      console.warn('Could not save chat history:', error);
    }
  }, [messages]);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.muted = isMuted;
    }
  }, [isMuted]);

  useEffect(() => {
    axios
      .get(`${API_BASE}/settings`)
      .then((res) => {
        setSettings(res.data);
        setStatus('Connected');
      })
      .catch(() => setStatus('Backend offline'));
  }, []);

  useEffect(
    () => () => {
      screenStreamRef.current?.getTracks().forEach((track) => track.stop());
    },
    []
  );

  const stopScreenShare = () => {
    const stream = screenStreamRef.current;
    screenStreamRef.current = null;
    stream?.getTracks().forEach((track) => track.stop());
    setIsSharingScreen(false);
  };

  const toggleScreenShare = async () => {
    if (screenStreamRef.current) {
      stopScreenShare();
      setStatus('Screen share ended');
      return;
    }

    if (!navigator.mediaDevices?.getDisplayMedia) {
      setStatus('Screen sharing is unavailable in this browser');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true });
      screenStreamRef.current = stream;
      stream.getVideoTracks().forEach((track) => {
        track.addEventListener('ended', stopScreenShare, { once: true });
      });
      setIsSharingScreen(true);
      setStatus('Screen linked — one frame attaches to your next message');
    } catch (error) {
      console.error('Screen sharing failed:', error);
      setStatus('Screen sharing cancelled');
    }
  };

  const captureScreenImage = async () => {
    const stream = screenStreamRef.current;
    const videoTrack = stream?.getVideoTracks()[0];
    if (!stream || !videoTrack) {
      throw new Error('Screen sharing ended before a frame could be captured.');
    }

    const video = document.createElement('video');
    video.srcObject = stream;
    video.muted = true;
    video.playsInline = true;

    try {
      await video.play();
      if (video.readyState < HTMLMediaElement.HAVE_CURRENT_DATA) {
        await new Promise<void>((resolve, reject) => {
          video.onloadeddata = () => resolve();
          video.onerror = () => reject(new Error('Could not read the shared screen.'));
        });
      }

      if (!video.videoWidth || !video.videoHeight) {
        throw new Error('Shared screen produced no video frame.');
      }

      const scale = Math.min(1, 1280 / video.videoWidth, 720 / video.videoHeight);
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
      const context = canvas.getContext('2d');
      if (!context) throw new Error('Could not capture shared screen.');
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/jpeg', 0.72).split(',')[1];
    } finally {
      video.pause();
      video.srcObject = null;
    }
  };

  const handleInterrupt = async () => {
    if (audioRef.current) {
      audioRef.current.pause();
      audioRef.current.currentTime = 0;
    }
    setIsSpeaking(false);
    try {
      await axios.post(`${API_BASE}/interrupt`);
      setStatus('Interrupted');
    } catch (error) {
      console.error('Interrupt failed:', error);
    }
  };

  const handleProviderChange = async (provider: string) => {
    setSwitchingProvider(true);
    setStatus(`Switching to ${provider}...`);
    try {
      const res = await axios.post(`${API_BASE}/settings`, { provider });
      setSettings((prev) =>
        prev
          ? {
              ...prev,
              provider: res.data.provider,
              model: res.data.model,
              supports_vision: res.data.supports_vision,
            }
          : prev
      );
      setStatus(res.data.message);
    } catch (error) {
      console.error(error);
      setStatus('Provider switch failed');
    } finally {
      setSwitchingProvider(false);
    }
  };

  const playAudio = (url: string) => {
    const audio = audioRef.current!;
    audio.src = url;
    audio.muted = isMuted;
    setIsSpeaking(true);
    setStatus('Speaking...');
    audio.onended = () => {
      setIsSpeaking(false);
      setStatus('Connected');
    };
    audio.onerror = () => {
      setIsSpeaking(false);
      setStatus('Connected');
    };
    void audio.play();
  };

  const handleSendText = async (submittedText = inputText) => {
    if (!submittedText.trim() || isThinking) return;
    setIsThinking(true);
    setStatus(isSharingScreen ? 'Capturing screen...' : `${companionName} is thinking...`);

    let image_b64: string | undefined;
    try {
      if (isSharingScreen) image_b64 = await captureScreenImage();
    } catch (error) {
      console.error('Screen capture failed:', error);
      setStatus('Screen capture failed');
      setIsThinking(false);
      return;
    }

    const text = submittedText.trim();
    const userMsg: Message = { role: 'user', content: text };
    setMessages((prev) => [...prev, userMsg]);
    setInputText('');
    setStatus(`${companionName} is thinking...`);

    try {
      const response = await axios.post(`${API_BASE}/chat`, {
        text,
        history: messages,
        image_b64,
      });

      if (response.status === 204) {
        setStatus('Interrupted');
        return;
      }

      const replyMsg: Message = { role: 'assistant', content: response.data.text };
      setMessages((prev) => [...prev, replyMsg]);
      if (response.data.vrm_state) setVrmState(response.data.vrm_state);

      if (response.data.audio_url) {
        playAudio(`${API_BASE}${response.data.audio_url}`);
      } else {
        setStatus('Connected');
      }
    } catch (error) {
      console.error(error);
      setStatus('Connection error');
    } finally {
      setIsThinking(false);
    }
  };

  const startBrowserSpeechRecognition = () => {
    const recognitionWindow = window as BrowserRecognitionWindow;
    const Recognition =
      recognitionWindow.SpeechRecognition ?? recognitionWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setStatus('Browser speech recognition unavailable');
      return;
    }

    try {
      const recognition = new Recognition();
      speechRecognitionRef.current = recognition;
      speechTranscriptRef.current = '';
      speechErrorRef.current = false;
      recognition.lang = navigator.language;
      recognition.interimResults = true;
      recognition.onresult = (event) => {
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const result = event.results[index];
          if (result.isFinal) speechTranscriptRef.current += result[0].transcript;
        }
      };
      recognition.onerror = (event) => {
        speechErrorRef.current = true;
        setStatus(
          event.error === 'not-allowed'
            ? 'Microphone permission denied'
            : `Speech recognition error: ${event.error}`
        );
      };
      recognition.onend = () => {
        const transcript = speechTranscriptRef.current.trim();
        const hadError = speechErrorRef.current;
        speechRecognitionRef.current = null;
        speechTranscriptRef.current = '';
        speechErrorRef.current = false;
        setIsRecording(false);
        if (hadError) return;
        if (transcript) {
          void handleSendText(transcript);
        } else {
          setStatus('No speech detected');
        }
      };
      recognition.start();
      setIsRecording(true);
      setStatus('Listening...');
    } catch (error) {
      console.error('Browser speech recognition failed to start:', error);
      speechRecognitionRef.current = null;
      setIsRecording(false);
      setStatus('Speech recognition could not start');
    }
  };

  const stopBrowserSpeechRecognition = () => {
    const recognition = speechRecognitionRef.current;
    if (recognition) {
      speechRecognitionRef.current = null;
      setStatus('Processing speech...');
      recognition.stop();
    }
  };

  const sendVoice = async (blob: Blob) => {
    const extensionByMimeType: Record<string, string> = {
      'audio/webm': 'webm',
      'audio/ogg': 'ogg',
      'audio/mp4': 'mp4',
      'audio/wav': 'wav',
      'audio/mpeg': 'mp3',
    };
    const mediaType = blob.type.split(';', 1)[0].toLowerCase();
    const extension = extensionByMimeType[mediaType];
    if (!extension) {
      setStatus('Unsupported browser audio format');
      return;
    }

    const formData = new FormData();
    formData.append('file', blob, `recording.${extension}`);
    formData.append('history', JSON.stringify(messages));
    setIsThinking(true);

    try {
      const response = await axios.post(`${API_BASE}/voice`, formData);

      if (response.status === 204) {
        setStatus('Interrupted');
        return;
      }

      if (response.data.user_text) {
        setMessages((prev) => [...prev, { role: 'user', content: response.data.user_text }]);
      }

      const replyMsg: Message = { role: 'assistant', content: response.data.text };
      setMessages((prev) => [...prev, replyMsg]);
      if (response.data.vrm_state) setVrmState(response.data.vrm_state);

      if (response.data.audio_url) {
        playAudio(`${API_BASE}${response.data.audio_url}`);
      } else {
        setStatus('Connected');
      }
    } catch (error) {
      console.error(error);
      setStatus('Voice processing failed');
    } finally {
      setIsThinking(false);
    }
  };

  const startRecording = async () => {
    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const activeStream = stream;
      if (!voicePressActiveRef.current) {
        activeStream.getTracks().forEach((track) => track.stop());
        return;
      }
      const mimeType = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'].find(
        (type) => MediaRecorder.isTypeSupported(type)
      );
      const mediaRecorder = new MediaRecorder(activeStream, mimeType ? { mimeType } : undefined);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        audioChunksRef.current.push(event.data);
      };

      mediaRecorder.onstop = () => {
        const recordingType = mediaRecorder.mimeType || audioChunksRef.current[0]?.type || '';
        const audioBlob = new Blob(audioChunksRef.current, { type: recordingType });
        activeStream.getTracks().forEach((track) => track.stop());
        void sendVoice(audioBlob);
      };

      mediaRecorder.start();
      setIsRecording(true);
      setStatus('Listening...');
    } catch (err) {
      stream?.getTracks().forEach((track) => track.stop());
      console.error('Mic error:', err);
      setStatus('Microphone access denied');
    }
  };

  const stopRecording = () => {
    const recorder = mediaRecorderRef.current;
    if (recorder?.state === 'recording') recorder.stop();
    setIsRecording(false);
    setStatus('Processing voice...');
  };

  const startVoiceInput = () => {
    voicePressActiveRef.current = true;
    if (settings && !settings.asr_enabled) {
      startBrowserSpeechRecognition();
      return;
    }
    void startRecording();
  };

  const stopVoiceInput = () => {
    voicePressActiveRef.current = false;
    if (settings && !settings.asr_enabled) {
      stopBrowserSpeechRecognition();
      return;
    }
    stopRecording();
  };

  const isActiveAudio = isSpeaking || isRecording;
  const visibleMessages = messages.filter((m) => m.role !== 'system');

  return (
    <div className="kage-shell">
      <div className="kage-ambient kage-ambient-crimson" />
      <div className="kage-ambient kage-ambient-indigo" />

      <div className="kage-frame">
        {/* Left Presence Stage */}
        <aside className="kage-stage">
          <div className="kage-brand-bar">
            <div>
              <p className="kage-kanji">声の影</p>
              <h1 className="kage-title">KOE-NO-KAGE</h1>
            </div>
            <span className={`kage-dot ${settings ? 'online' : 'offline'}`} title={status} />
          </div>

          <div className="kage-presence-center">
            <motion.div
              className={`kage-avatar-ring ${isActiveAudio ? 'speaking' : ''} ${isThinking ? 'thinking' : ''}`}
              animate={{ y: [0, -8, 0] }}
              transition={{ duration: 5.5, repeat: Infinity, ease: 'easeInOut' }}
            >
              <Suspense fallback={<KageEmblemSVG active={isActiveAudio || isThinking} />}>
                <VrmViewer
                  modelUrl={import.meta.env.VITE_VRM_MODEL_URL ?? '/models/miko.vrm'}
                  vrmState={vrmState}
                  audioElement={audioRef.current}
                  fallback={<KageEmblemSVG active={isActiveAudio || isThinking} />}
                />
              </Suspense>
            </motion.div>

            <div className="kage-persona-caption">
              <span className="kage-persona-name">{companionName}</span>
              <span className="kage-persona-sub">Shadow of Voice</span>
            </div>

            <div className="kage-visualizer" aria-hidden="true">
              {WAVE_WEIGHTS.map((weight, idx) => (
                <motion.div
                  key={idx}
                  className="kage-viz-bar"
                  animate={
                    isActiveAudio
                      ? {
                          height: [
                            8,
                            Math.round(14 + weight * 30),
                            Math.round(8 + weight * 12),
                            Math.round(18 + weight * 26),
                            8,
                          ],
                        }
                      : isThinking
                        ? { height: [8, Math.round(10 + weight * 12), 8] }
                        : { height: 6 }
                  }
                  transition={{
                    duration: isActiveAudio ? 0.55 + (idx % 3) * 0.12 : 1.4,
                    repeat: Infinity,
                    delay: idx * 0.06,
                    ease: 'easeInOut',
                  }}
                />
              ))}
            </div>

            <div className="kage-status-row">
              <div className="kage-status-pill">
                {isThinking ? (
                  <Sparkles size={14} className="kage-spin-pulse" />
                ) : (
                  <Moon size={14} />
                )}
                <span>{status}</span>
              </div>

              {(isThinking || isSpeaking) && (
                <button
                  className="kage-interrupt-btn"
                  onClick={handleInterrupt}
                  title="Interrupt generation or speech"
                  aria-label="Interrupt"
                >
                  <Square size={12} fill="currentColor" />
                  <span>Stop</span>
                </button>
              )}
            </div>
          </div>

          <div className="kage-stage-footer">
            <Cpu size={14} />
            <span className="kage-model-tag">
              {settings ? `${settings.provider} · ${settings.model ?? 'default'}` : 'Initializing...'}
            </span>
          </div>
        </aside>

        {/* Right Dialogue Chamber */}
        <main className="kage-dialogue">
          <header className="kage-header">
            <div className="kage-header-id">
              <h2>{companionName}</h2>
              <div className="kage-cap-pills">
                {settings?.supports_vision && <span className="kage-chip">Vision</span>}
                <span className="kage-chip">
                  {settings?.asr_enabled ? 'Server ASR' : 'Web Speech'}
                </span>
              </div>
            </div>

            <div className="kage-header-controls">
              <select
                className="kage-provider-select"
                value={settings?.provider ?? ''}
                disabled={!settings || switchingProvider || isThinking || isSharingScreen}
                onChange={(e) => handleProviderChange(e.target.value)}
                aria-label="Select LLM provider"
              >
                {(settings?.available_providers ?? []).map((p) => (
                  <option key={p} value={p}>
                    {p}
                  </option>
                ))}
              </select>

              <button
                className={`kage-icon-btn ${isMuted ? 'muted' : ''}`}
                onClick={() => setIsMuted((prev) => !prev)}
                title={isMuted ? 'Unmute voice playback' : 'Mute voice playback'}
                aria-label={isMuted ? 'Unmute voice playback' : 'Mute voice playback'}
              >
                {isMuted ? <VolumeX size={17} /> : <Volume2 size={17} />}
              </button>

              <button
                className="kage-icon-btn danger"
                onClick={() => setMessages([])}
                disabled={visibleMessages.length === 0 || isThinking}
                title="Clear conversation history"
                aria-label="Clear conversation history"
              >
                <Trash2 size={17} />
              </button>
            </div>
          </header>

          <section className="kage-messages">
            {visibleMessages.length === 0 ? (
              <div className="kage-empty-state">
                <p className="kage-empty-kanji">声の影</p>
                <h3>Speak, and the shadow answers.</h3>
                <p className="kage-empty-sub">
                  {companionName} is listening. Type a prompt, hold the microphone to speak, or
                  share your screen for visual context.
                </p>
                <div className="kage-starter-grid">
                  {STARTER_PROMPTS.map((prompt) => (
                    <button
                      key={prompt}
                      className="kage-starter-chip"
                      onClick={() => void handleSendText(prompt)}
                      disabled={isThinking || !settings}
                    >
                      {prompt}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              <AnimatePresence initial={false}>
                {visibleMessages.map((msg, i) => (
                  <motion.div
                    key={`${msg.role}-${i}`}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.22 }}
                    className={`kage-message-row ${msg.role === 'user' ? 'user' : 'assistant'}`}
                  >
                    <span className="kage-message-sender">
                      {msg.role === 'user' ? 'You' : companionName}
                    </span>
                    <div className={`kage-bubble ${msg.role === 'user' ? 'user' : 'assistant'}`}>
                      {msg.content}
                    </div>
                  </motion.div>
                ))}
              </AnimatePresence>
            )}

            {isThinking && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                className="kage-message-row assistant"
              >
                <span className="kage-message-sender">{companionName}</span>
                <div className="kage-bubble assistant kage-typing">
                  <span />
                  <span />
                  <span />
                </div>
              </motion.div>
            )}
            <div ref={messagesEndRef} />
          </section>

          <footer className="kage-composer-wrap">
            {isSharingScreen && (
              <div className="kage-vision-banner">
                <span>Screen vision active — a single frame attaches to your next message</span>
                <button onClick={stopScreenShare}>Disconnect</button>
              </div>
            )}

            <div className="kage-composer">
              <button
                className={`kage-tool-btn ${isSharingScreen ? 'active-vision' : ''}`}
                onClick={toggleScreenShare}
                disabled={!settings?.supports_vision && !isSharingScreen}
                title={
                  settings?.supports_vision
                    ? isSharingScreen
                      ? 'Stop sharing screen'
                      : 'Share screen for visual context'
                    : 'Screen vision requires Gemini, OpenAI, or Anthropic'
                }
                aria-label={isSharingScreen ? 'Stop sharing screen' : 'Share screen'}
              >
                {isSharingScreen ? <MonitorX size={18} /> : <MonitorUp size={18} />}
              </button>

              <button
                className={`kage-tool-btn ${isRecording ? 'active-mic' : ''}`}
                onPointerDown={startVoiceInput}
                onPointerUp={stopVoiceInput}
                onPointerCancel={stopVoiceInput}
                disabled={isThinking || switchingProvider}
                title={
                  settings?.asr_enabled
                    ? 'Hold to record voice'
                    : 'Hold for browser speech recognition'
                }
                aria-label="Hold to speak"
              >
                <Mic size={18} />
              </button>

              <div className="kage-input-shell">
                <input
                  type="text"
                  className="kage-input"
                  placeholder={`Address ${companionName}...`}
                  value={inputText}
                  onChange={(e) => setInputText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      void handleSendText();
                    }
                  }}
                />
              </div>

              <button
                className="kage-send-btn"
                onClick={() => void handleSendText()}
                disabled={!inputText.trim() || isThinking}
                aria-label="Send message"
              >
                <Send size={18} />
              </button>
            </div>
          </footer>
        </main>
      </div>
    </div>
  );
};

export default App;
