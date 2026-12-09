import React, { lazy, Suspense, useState, useRef, useEffect } from 'react';
import axios from 'axios';
import { motion, AnimatePresence } from 'framer-motion';
import { Mic, Send, Volume2, Sparkles, Heart, MonitorUp, MonitorX, Trash2 } from 'lucide-react';
import type { VrmState } from './components/VrmViewer';

const API_BASE = import.meta.env.VITE_API_BASE || "";
const VrmViewer = lazy(() => import('./components/VrmViewer'));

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
  provider: string;
  model: string | null;
  available_providers: string[];
  supports_vision: boolean;
  asr_enabled: boolean;
}

const RikoSVG = () => (
  <svg viewBox="0 0 200 200" className="riko-avatar">
    <circle cx="100" cy="100" r="90" fill="#fff" />
    <path d="M40 80 Q 100 20 160 80" stroke="#ff7eb9" strokeWidth="8" fill="none" />
    <circle cx="70" cy="90" r="10" fill="#2d3436" />
    <circle cx="130" cy="90" r="10" fill="#2d3436" />
    <path d="M80 130 Q 100 150 120 130" stroke="#ff7eb9" strokeWidth="5" fill="none" />
    <path d="M50 100 Q 60 110 70 100" stroke="#ffadd2" strokeWidth="3" fill="none" />
    <path d="M130 100 Q 140 110 150 100" stroke="#ffadd2" strokeWidth="3" fill="none" />
  </svg>
);

const App: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem('riko-chat-history') ?? '[]');
      if (!Array.isArray(saved)) return [];
      return saved
        .filter((message): message is Message =>
          message
          && (message.role === 'user' || message.role === 'assistant')
          && typeof message.content === 'string'
        )
        .slice(-100);
    } catch (error) {
      console.warn("Could not restore saved chat history:", error);
      return [];
    }
  });
  const [inputText, setInputText] = useState("");
  const [isRecording, setIsRecording] = useState(false);
  const [status, setStatus] = useState("Ready to chat");
  const [isThinking, setIsThinking] = useState(false);
  const [vrmState, setVrmState] = useState<VrmState | null>(null);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [switchingProvider, setSwitchingProvider] = useState(false);
  const [isSharingScreen, setIsSharingScreen] = useState(false);

  const messagesEndRef = useRef<HTMLDivElement>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const audioChunksRef = useRef<Blob[]>([]);
  const screenStreamRef = useRef<MediaStream | null>(null);
  const speechRecognitionRef = useRef<BrowserRecognitionLike | null>(null);
  const speechTranscriptRef = useRef("");
  const speechErrorRef = useRef(false);
  const voicePressActiveRef = useRef(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  if (audioRef.current === null) {
    audioRef.current = new Audio();
  }

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  useEffect(() => {
    try {
      localStorage.setItem(
        'riko-chat-history',
        JSON.stringify(messages.filter(message => message.role !== 'system').slice(-100))
      );
    } catch (error) {
      console.warn("Could not save chat history:", error);
    }
  }, [messages]);

  useEffect(() => {
    axios.get(`${API_BASE}/settings`)
      .then(res => setSettings(res.data))
      .catch(() => setStatus("Failed to load settings"));
  }, []);

  useEffect(() => () => {
    screenStreamRef.current?.getTracks().forEach(track => track.stop());
  }, []);

  const stopScreenShare = () => {
    const stream = screenStreamRef.current;
    screenStreamRef.current = null;
    stream?.getTracks().forEach(track => track.stop());
    setIsSharingScreen(false);
  };

  const toggleScreenShare = async () => {
    if (screenStreamRef.current) {
      stopScreenShare();
      setStatus("Screen sharing stopped");
      return;
    }

    if (!navigator.mediaDevices?.getDisplayMedia) {
      setStatus("Screen sharing is not available in this browser");
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getDisplayMedia({ video: true });
      screenStreamRef.current = stream;
      stream.getVideoTracks().forEach(track => {
        track.addEventListener('ended', stopScreenShare, { once: true });
      });
      setIsSharingScreen(true);
      setStatus("Screen shared; a screenshot is sent with your next message");
    } catch (error) {
      console.error("Screen sharing failed:", error);
      setStatus("Screen sharing was not started");
    }
  };

  const captureScreenImage = async () => {
    const stream = screenStreamRef.current;
    const videoTrack = stream?.getVideoTracks()[0];
    if (!stream || !videoTrack) {
      throw new Error("Screen sharing ended before a screenshot could be captured.");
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
          video.onerror = () => reject(new Error("Could not read the shared screen."));
        });
      }

      if (!video.videoWidth || !video.videoHeight) {
        throw new Error("The shared screen has no capturable video frame.");
      }

      const scale = Math.min(1, 1280 / video.videoWidth, 720 / video.videoHeight);
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(video.videoWidth * scale));
      canvas.height = Math.max(1, Math.round(video.videoHeight * scale));
      const context = canvas.getContext('2d');
      if (!context) throw new Error("Could not capture the shared screen.");
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      return canvas.toDataURL('image/jpeg', 0.72).split(',')[1];
    } finally {
      video.pause();
      video.srcObject = null;
    }
  };

  const handleProviderChange = async (provider: string) => {
    setSwitchingProvider(true);
    setStatus(`Switching to ${provider}...`);
    try {
      const res = await axios.post(`${API_BASE}/settings`, { provider });
      setSettings(prev => prev ? {
        ...prev,
        provider: res.data.provider,
        model: res.data.model,
        supports_vision: res.data.supports_vision,
      } : prev);
      setStatus(res.data.message);
    } catch (error) {
      console.error(error);
      setStatus("Failed to switch provider");
    } finally {
      setSwitchingProvider(false);
    }
  };

  const handleSendText = async (submittedText = inputText) => {
    if (!submittedText.trim() || isThinking) return;
    setIsThinking(true);
    setStatus(isSharingScreen ? "Capturing screen..." : "Thinking...");

    let image_b64: string | undefined;
    try {
      if (isSharingScreen) image_b64 = await captureScreenImage();
    } catch (error) {
      console.error("Screen capture failed:", error);
      setStatus("Could not capture the shared screen");
      setIsThinking(false);
      return;
    }

    const text = submittedText;
    const userMsg: Message = { role: 'user', content: text };
    setMessages(prev => [...prev, userMsg]);
    setInputText("");
    setStatus("Thinking...");

    try {
      const response = await axios.post(`${API_BASE}/chat`, {
        text,
        history: messages,
        image_b64,
      });
      
      const rikoMsg: Message = { role: 'assistant', content: response.data.text };
      setMessages(prev => [...prev, rikoMsg]);
      if (response.data.vrm_state) setVrmState(response.data.vrm_state);

      if (response.data.audio_url) {
        playAudio(`${API_BASE}${response.data.audio_url}`);
      }
      setStatus("Ready");
    } catch (error) {
      console.error(error);
      setStatus("Error connecting to server");
    } finally {
      setIsThinking(false);
    }
  };

  const startBrowserSpeechRecognition = () => {
    const recognitionWindow = window as BrowserRecognitionWindow;
    const Recognition = recognitionWindow.SpeechRecognition ?? recognitionWindow.webkitSpeechRecognition;
    if (!Recognition) {
      setStatus("Browser speech recognition is not available here");
      return;
    }

    try {
      const recognition = new Recognition();
      speechRecognitionRef.current = recognition;
      speechTranscriptRef.current = "";
      speechErrorRef.current = false;
      recognition.lang = navigator.language;
      recognition.interimResults = true;
      recognition.onresult = event => {
        for (let index = event.resultIndex; index < event.results.length; index += 1) {
          const result = event.results[index];
          if (result.isFinal) speechTranscriptRef.current += result[0].transcript;
        }
      };
      recognition.onerror = event => {
        speechErrorRef.current = true;
        setStatus(event.error === 'not-allowed'
          ? "Microphone permission denied"
          : `Speech recognition failed: ${event.error}`);
      };
      recognition.onend = () => {
        const transcript = speechTranscriptRef.current.trim();
        const hadError = speechErrorRef.current;
        speechRecognitionRef.current = null;
        speechTranscriptRef.current = "";
        speechErrorRef.current = false;
        setIsRecording(false);
        if (hadError) return;
        if (transcript) {
          void handleSendText(transcript);
        } else {
          setStatus("No speech detected");
        }
      };
      recognition.start();
      setIsRecording(true);
      setStatus("Listening...");
    } catch (error) {
      console.error("Browser speech recognition could not start:", error);
      speechRecognitionRef.current = null;
      setIsRecording(false);
      setStatus("Browser speech recognition could not start");
    }
  };

  const stopBrowserSpeechRecognition = () => {
    const recognition = speechRecognitionRef.current;
    if (recognition) {
      speechRecognitionRef.current = null;
      setStatus("Processing speech...");
      recognition.stop();
    }
  };

  const startRecording = async () => {
    let stream: MediaStream | null = null;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const activeStream = stream;
      if (!voicePressActiveRef.current) {
        activeStream.getTracks().forEach(track => track.stop());
        return;
      }
      const mimeType = [
        'audio/webm;codecs=opus',
        'audio/ogg;codecs=opus',
        'audio/mp4',
      ].find(type => MediaRecorder.isTypeSupported(type));
      const mediaRecorder = new MediaRecorder(activeStream, mimeType ? { mimeType } : undefined);
      mediaRecorderRef.current = mediaRecorder;
      audioChunksRef.current = [];

      mediaRecorder.ondataavailable = (event) => {
        audioChunksRef.current.push(event.data);
      };

      mediaRecorder.onstop = async () => {
        const recordingType = mediaRecorder.mimeType || audioChunksRef.current[0]?.type || '';
        const audioBlob = new Blob(audioChunksRef.current, { type: recordingType });
        activeStream.getTracks().forEach(track => track.stop());
        sendVoice(audioBlob);
      };

      mediaRecorder.start();
      setIsRecording(true);
      setStatus("Listening...");
    } catch (err) {
      stream?.getTracks().forEach(track => track.stop());
      console.error("Mic error:", err);
      setStatus("Microphone access denied");
    }
  };

  const stopRecording = () => {
    const recorder = mediaRecorderRef.current;
    if (recorder?.state === 'recording') recorder.stop();
    setIsRecording(false);
    setStatus("Processing voice...");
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

  const sendVoice = async (blob: Blob) => {
    const extensionByMimeType: Record<string, string> = {
      "audio/webm": "webm",
      "audio/ogg": "ogg",
      "audio/mp4": "mp4",
      "audio/wav": "wav",
      "audio/mpeg": "mp3",
    };
    const mediaType = blob.type.split(";", 1)[0].toLowerCase();
    const extension = extensionByMimeType[mediaType];
    if (!extension) {
      setStatus("This browser's audio recording format is not supported");
      return;
    }

    const formData = new FormData();
    formData.append('file', blob, `recording.${extension}`);
    formData.append('history', JSON.stringify(messages));
    setIsThinking(true);

    try {
      const response = await axios.post(`${API_BASE}/voice`, formData);
      
      if (response.data.user_text) {
        setMessages(prev => [...prev, { role: 'user', content: response.data.user_text }]);
      }
      
      const rikoMsg: Message = { role: 'assistant', content: response.data.text };
      setMessages(prev => [...prev, rikoMsg]);
      if (response.data.vrm_state) setVrmState(response.data.vrm_state);

      if (response.data.audio_url) {
        playAudio(`${API_BASE}${response.data.audio_url}`);
      }
      setStatus("Ready");
    } catch (error) {
      console.error(error);
      setStatus("Voice processing failed");
    } finally {
      setIsThinking(false);
    }
  };

  const playAudio = (url: string) => {
    const audio = audioRef.current!;
    audio.src = url;
    setStatus("Speaking...");
    audio.onended = () => setStatus("Ready");
    audio.play();
  };

  return (
    <div className="app-container">
      {/* Left: Riko View */}
      <div className="riko-view">
        <motion.div
          className="riko-avatar-container"
          animate={{ y: [0, -10, 0] }}
          transition={{ duration: 4, repeat: Infinity, ease: "easeInOut" }}
        >
          <Suspense fallback={<RikoSVG />}>
            <VrmViewer
              modelUrl={import.meta.env.VITE_VRM_MODEL_URL ?? "/models/riko.vrm"}
              vrmState={vrmState}
              audioElement={audioRef.current}
              fallback={<RikoSVG />}
            />
          </Suspense>
        </motion.div>
        
        <div className="status-badge">
          {isThinking ? <Sparkles size={16} className="animate-pulse" /> : <Heart size={16} fill={status === "Ready" ? "var(--primary)" : "none"} />}
          {status}
        </div>

        <div className="visualizer">
          {[...Array(8)].map((_, i) => (
            <motion.div 
              key={i}
              className="viz-bar"
              animate={status === "Speaking..." || isRecording ? { height: [10, Math.random() * 40 + 10, 10] } : { height: 10 }}
              transition={{ duration: 0.2, repeat: Infinity }}
            />
          ))}
        </div>
      </div>

      {/* Right: Chat View */}
      <div className="chat-view">
        <div className="chat-header">
          <h2>Riko AI 🌸</h2>
          <div className="flex gap-2">
            <select
              className="provider-select"
              value={settings?.provider ?? ""}
              disabled={!settings || switchingProvider || isThinking || isSharingScreen}
              onChange={(e) => handleProviderChange(e.target.value)}
            >
              {(settings?.available_providers ?? []).map(p => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
            <button
              className="header-action-btn"
              onClick={() => setMessages([])}
              disabled={messages.length === 0 || isThinking}
              title="Clear chat history"
              aria-label="Clear chat history"
            >
              <Trash2 size={18} />
            </button>
            <Volume2 size={20} color="#ccc" />
          </div>
        </div>

        <div className="messages-list">
          <AnimatePresence>
            {messages.filter(m => m.role !== 'system').map((msg, i) => (
              <motion.div 
                key={i}
                initial={{ opacity: 0, y: 10, scale: 0.95 }}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                className={`message-bubble ${msg.role === 'user' ? 'message-user' : 'message-riko'}`}
              >
                {msg.content}
              </motion.div>
            ))}
            {isThinking && (
              <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="message-bubble message-riko">
                ...
              </motion.div>
            )}
          </AnimatePresence>
          <div ref={messagesEndRef} />
        </div>

        <div className="chat-input-area">
          <button
            className={`action-btn screen-share-btn ${isSharingScreen ? 'active' : ''}`}
            onClick={toggleScreenShare}
            disabled={!settings?.supports_vision && !isSharingScreen}
            title={
              settings?.supports_vision
                ? (isSharingScreen ? "Stop sharing your screen" : "Share your screen for visual context")
                : "Screen vision is available with Gemini, OpenAI, and Anthropic providers"
            }
            aria-label={isSharingScreen ? "Stop sharing screen" : "Share screen"}
          >
            {isSharingScreen ? <MonitorX size={20} /> : <MonitorUp size={20} />}
          </button>
          <button 
            className={`action-btn mic-btn ${isRecording ? 'active' : ''}`}
            onPointerDown={startVoiceInput}
            onPointerUp={stopVoiceInput}
            onPointerCancel={stopVoiceInput}
            disabled={isThinking || switchingProvider}
            title={settings?.asr_enabled
              ? "Hold to record"
              : "Hold to use browser speech recognition"}
            aria-label="Hold to speak"
          >
            <Mic size={20} />
          </button>
          
          <div className="input-wrapper">
            <input 
              type="text" 
              className="chat-input" 
              placeholder="Type a message, senpai..."
              value={inputText}
              onChange={(e) => setInputText(e.target.value)}
              onKeyPress={(e) => e.key === 'Enter' && handleSendText()}
            />
          </div>

          <button className="action-btn" onClick={() => handleSendText()}>
            <Send size={20} />
          </button>
        </div>
      </div>
    </div>
  );
};

export default App;
