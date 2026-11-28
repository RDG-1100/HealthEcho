
import { useEffect, useRef, useState } from "react";
import { Mic, MicOff } from "lucide-react";

const API_URL = "http://127.0.0.1:8000";

export default function VoiceOrb({
  onTranscript,
  onListeningChange,
  disabled,
}) {
  const [isListening, setIsListening] = useState(false);

  const recorderRef = useRef(null);
  const streamRef = useRef(null);
  const chunksRef = useRef([]);
  const silenceFrameRef = useRef(null);
  const audioContextRef = useRef(null);
  const hasDetectedVoiceRef = useRef(false);
  const lastVoiceAtRef = useRef(0);

  const updateListening = (value) => {
    setIsListening(value);
    onListeningChange(value);
  };

  const releaseMicrophone = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
  };

  const stopSilenceDetection = () => {
    if (silenceFrameRef.current !== null) {
      cancelAnimationFrame(silenceFrameRef.current);
      silenceFrameRef.current = null;
    }

    if (audioContextRef.current) {
      const context = audioContextRef.current;
      audioContextRef.current = null;

      if (context.state !== "closed") {
        context.close().catch(console.error);
      }
    }
  };

  const startSilenceDetection = async (stream, recorder) => {
    try {
      const AudioContextClass =
        window.AudioContext || window.webkitAudioContext;

      if (!AudioContextClass) {
        console.warn("AudioContext unavailable; use manual recording stop.");
        return;
      }

      const context = new AudioContextClass();
      audioContextRef.current = context;

      await context.resume();

      const analyser = context.createAnalyser();
      analyser.fftSize = 2048;

      const microphone = context.createMediaStreamSource(stream);
      microphone.connect(analyser);

      const samples = new Float32Array(analyser.fftSize);

      const SILENCE_DURATION = 1800;
      const VOICE_THRESHOLD = 0.015;

      hasDetectedVoiceRef.current = false;
      lastVoiceAtRef.current = 0;

      const detectSilence = () => {
        if (recorder.state !== "recording") return;

        analyser.getFloatTimeDomainData(samples);

        let sum = 0;

        for (let i = 0; i < samples.length; i++) {
          sum += samples[i] * samples[i];
        }

        const rms = Math.sqrt(sum / samples.length);
        const now = performance.now();

        if (rms > VOICE_THRESHOLD) {
          hasDetectedVoiceRef.current = true;
          lastVoiceAtRef.current = now;
        }

        if (
          hasDetectedVoiceRef.current &&
          now - lastVoiceAtRef.current >= SILENCE_DURATION
        ) {
          console.log("Silence detected. Automatically stopping recording.");

          recorder.stop();
          return;
        }

        silenceFrameRef.current =
          requestAnimationFrame(detectSilence);
      };

      detectSilence();
    } catch (error) {
      console.error("Silence detection error:", error);
    }
  };

  const uploadRecording = async (audioBlob, mimeType, recordingStoppedAt) => {
    if (!audioBlob || audioBlob.size === 0) {
      console.error("No audio was recorded.");
      return;
    }

    const sttStartedAt = performance.now();

    try {
      const extension = mimeType.includes("mp4")
        ? "mp4"
        : mimeType.includes("ogg")
        ? "ogg"
        : "webm";

      const formData = new FormData();

      formData.append(
        "audio",
        audioBlob,
        `health-echo-recording.${extension}`
      );

      const response = await fetch(`${API_URL}/api/stt`, {
        method: "POST",
        body: formData,
      });

      const responseReceivedAt = performance.now();

      const data = await response.json();

      const transcriptionCompletedAt = performance.now();

      console.group("HealthEcho — STT Performance");

      console.log(
        "Recording stopped → STT request started:",
        `${(sttStartedAt - recordingStoppedAt).toFixed(0)} ms`
      );

      console.log(
        "STT request → response received:",
        `${(responseReceivedAt - sttStartedAt).toFixed(0)} ms`
      );

      console.log(
        "Response parsing:",
        `${(transcriptionCompletedAt - responseReceivedAt).toFixed(0)} ms`
      );

      console.log(
        "Total recording stopped → transcription completed:",
        `${(transcriptionCompletedAt - recordingStoppedAt).toFixed(0)} ms`
      );

      console.groupEnd();

      if (!response.ok) {
        throw new Error(
          data.detail || "Speech recognition failed."
        );
      }

      if (!data.transcript || !data.language_code) {
        throw new Error("Speech recognition returned incomplete data.");
      }

      console.log("Detected transcript:", data.transcript);
      console.log("Detected language:", data.language_code);
      console.log(
        "Language confidence:",
        data.language_probability
      );

      onTranscript(data.transcript, data.language_code);

    } catch (error) {
      console.error("Speech recognition error:", error);
      alert(error.message || "Could not recognize your speech.");
    }
  };

  const startRecording = async () => {
    if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) {
      alert(
        "Audio recording is not supported in this browser. Please use an updated version of Google Chrome."
      );
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: true,
      });

      streamRef.current = stream;

      const mimeTypes = [
        "audio/webm;codecs=opus",
        "audio/webm",
        "audio/mp4",
      ];

      const selectedMimeType = mimeTypes.find((type) =>
        MediaRecorder.isTypeSupported(type)
      );

      const recorder = selectedMimeType
        ? new MediaRecorder(stream, { mimeType: selectedMimeType })
        : new MediaRecorder(stream);

      recorderRef.current = recorder;
      chunksRef.current = [];

      recorder.ondataavailable = (event) => {
        if (event.data && event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onerror = (event) => {
        console.error("Recording error:", event.error);
        stopSilenceDetection();
        releaseMicrophone();
        updateListening(false);
      };

      recorder.onstop = async () => {
        const audioBlob = new Blob(chunksRef.current, {
          type: recorder.mimeType || "audio/webm",
        });

        const mimeType = recorder.mimeType || "audio/webm";

        recorderRef.current = null;
        chunksRef.current = [];

        stopSilenceDetection();
        releaseMicrophone();
        updateListening(false);

        const recordingStoppedAt = performance.now();

        await uploadRecording(
          audioBlob,
          mimeType,
          recordingStoppedAt
        );
      };

      recorder.start();
      updateListening(true);
      startSilenceDetection(stream, recorder);

    } catch (error) {
      console.error("Could not access microphone:", error);
      releaseMicrophone();
      updateListening(false);

      alert(
        "Could not access your microphone. Please allow microphone permission and try again."
      );
    }
  };

  const stopRecording = () => {
    const recorder = recorderRef.current;

    if (recorder && recorder.state !== "inactive") {
      recorder.stop();
    }
  };

  const handleClick = () => {
    if (isListening) {
      stopRecording();
    } else {
      startRecording();
    }
  };

  useEffect(() => {
    return () => {
      const recorder = recorderRef.current;

      if (recorder && recorder.state !== "inactive") {
        recorder.onstop = null;
        recorder.stop();
      }

      stopSilenceDetection();
      releaseMicrophone();
    };
  }, []);

  return (
    <button
      className={`voice-orb ${isListening ? "listening" : ""}`}
      aria-label={isListening ? "Stop listening" : "Start speaking"}
      onClick={handleClick}
      disabled={disabled}
    >
      {isListening ? (
        <MicOff size={26} strokeWidth={2} className="mic-icon" />
      ) : (
        <Mic size={28} strokeWidth={2} className="mic-icon" />
      )}

      {isListening && (
        <div className="sine-wave">
          <svg
            className="sine-wave-svg"
            viewBox="0 0 200 20"
            preserveAspectRatio="none"
          >
            <path
              className="sine-path"
              d="M0,10 C10,0 20,20 30,10 C40,0 50,20 60,10 C70,0 80,20 90,10 C100,0 110,20 120,10 C130,0 140,20 150,10 C160,0 170,20 180,10 C190,0 195,10 200,10"
              fill="none"
              stroke="white"
              strokeWidth="2"
              strokeLinecap="round"
            />
          </svg>
        </div>
      )}
    </button>
  );
}
