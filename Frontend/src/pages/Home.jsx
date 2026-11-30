
import { useCallback, useEffect, useRef, useState } from "react";
import Background from "../assets/Background.jpeg";
import Header from "../components/Header";
import VoiceOrb from "../components/VoiceOrb";

export default function Home() {
  const [messages, setMessages] = useState([]);
  const [isListening, setIsListening] = useState(false);
  const [isThinking, setIsThinking] = useState(false);
  const [isSpeaking, setIsSpeaking] = useState(false);

  const messagesRef = useRef([]);
  const audioRef = useRef(null);
  const messagesEndRef = useRef(null);
  const conversationIdRef = useRef(
    typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `health-echo-${Date.now()}`
  );

  const stopCurrentAudio = useCallback(() => {
    const audio = audioRef.current;
    if (!audio) return;

    audio.onended = null;
    audio.onerror = null;
    audio.pause();

    if (audio.src.startsWith("blob:")) {
      URL.revokeObjectURL(audio.src);
    }

    audioRef.current = null;
  }, []);

  useEffect(() => stopCurrentAudio, [stopCurrentAudio]);

  const prepareSpeech = useCallback(async (text, languageCode) => {
    try {
      const response = await fetch(
        "http://127.0.0.1:8000/api/tts",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            text,
            language_code: languageCode,
          }),
        }
      );

      if (!response.ok) {
        throw new Error("Speech generation failed");
      }

      const audioBlob = await response.blob();
      return URL.createObjectURL(audioBlob);
    } catch (error) {
      console.error("TTS error:", error);
      return null;
    }
  }, []);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({
      behavior: "smooth",
      block: "end",
    });
  }, [messages, isThinking]);

  const handleTranscript = useCallback(async (
    transcript,
    languageCode
  ) => {
    const userMessage = {
      id: Date.now(),
      role: "user",
      text: transcript,
    };

    const updatedMessages = [
      ...messagesRef.current,
      userMessage,
    ];

    messagesRef.current = updatedMessages;
    setMessages(updatedMessages);
    setIsThinking(true);

    const chatStartedAt = performance.now();

    try {
      const response = await fetch(
        "http://127.0.0.1:8000/api/chat",
        {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
          },
          body: JSON.stringify({
            messages: updatedMessages.slice(-30).map((message) => ({
              role: message.role,
              content: message.text,
            })),
            language_code: languageCode,
            conversation_id: conversationIdRef.current,
          }),
        }
      );

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || "Backend request failed");
      }

      const data = await response.json();
      const chatCompletedAt = performance.now();

      console.log(
        "HealthEcho — Chat API response:",
        `${(chatCompletedAt - chatStartedAt).toFixed(0)} ms`
      );

      const ttsStartedAt = performance.now();

      const audioUrl = await prepareSpeech(
        data.reply,
        languageCode
      );

      const ttsCompletedAt = performance.now();

      console.log(
        "HealthEcho — TTS generation:",
        `${(ttsCompletedAt - ttsStartedAt).toFixed(0)} ms`
      );

      const assistantMessage = {
        id: Date.now() + 1,
        role: "assistant",
        text: data.reply,
        safety: data.safety || null,
      };

      const finalMessages = [
        ...messagesRef.current,
        assistantMessage,
      ];

      messagesRef.current = finalMessages;
      setMessages(finalMessages);

      if (audioUrl) {
        setIsSpeaking(true);

        let audio;

        try {
          audio = new Audio(audioUrl);
          audioRef.current = audio;

          const finishPlayback = () => {
            if (audioRef.current !== audio) return;

            URL.revokeObjectURL(audioUrl);
            audioRef.current = null;
            setIsSpeaking(false);
          };

          audio.onended = finishPlayback;
          audio.onerror = () => {
            console.error("Audio playback failed");
            finishPlayback();
          };

          const playbackStartedAt = performance.now();

          await audio.play();

          console.log(
            "HealthEcho — Audio playback startup:",
            `${(performance.now() - playbackStartedAt).toFixed(0)} ms`
          );
        } catch (error) {
          console.error("Audio playback error:", error);

          if (audio) {
            audio.onended = null;
            audio.onerror = null;
            audio.pause();
          }

          URL.revokeObjectURL(audioUrl);
          audioRef.current = null;
          setIsSpeaking(false);
        }
      }

    } catch (error) {
      console.error("Chat error:", error);

      const errorMessage = {
        id: Date.now() + 1,
        role: "assistant",
        text: "I'm having trouble responding right now. Please try again.",
        safety: null,
      };

      const finalMessages = [
        ...messagesRef.current,
        errorMessage,
      ];

      messagesRef.current = finalMessages;
      setMessages(finalMessages);

    } finally {
      setIsThinking(false);
    }
  }, [prepareSpeech]);

  const latestAssistantMessage = [...messages]
  .reverse()
  .find((message) => message.role === "assistant");

const latestEmergency =
  latestAssistantMessage?.safety?.emergency_detected === true;

  return (
    <main
      className="home"
      style={{ backgroundImage: `url(${Background})` }}
    >
      <div className="overlay" />

      <Header />

      <section className="hero-content">
        <h1>Your voice, our care.</h1>
      </section>

      {messages.length > 0 && (
        <section className="conversation-panel">
          <div className="conversation-header">
            <span>HealthEcho</span>

            <span
              className={`conversation-status ${
                latestEmergency ? "status-emergency" : ""
              }`}
            >
              {isThinking
                ? "Thinking..."
                : isSpeaking
                ? "Speaking..."
                : latestEmergency
                ? "Emergency guidance"
                : "Voice conversation"}
            </span>
          </div>

          <div className="conversation-messages">
            {messages.map((message) => {
              const isEmergency =
                message.safety?.emergency_detected === true;

              return (
                <div
                  key={message.id}
                  className={`message-bubble ${
                    message.role
                  } ${isEmergency ? "emergency-message" : ""}`}
                  role={isEmergency ? "alert" : undefined}
                >
                  {isEmergency && (
                    <div className="emergency-heading">
                      <span className="emergency-icon">!</span>
                      <span>Potential emergency warning</span>
                    </div>
                  )}

                  <div>{message.text}</div>

                  {isEmergency &&
                    message.safety.detected_signs?.length > 0 && (
                      <div className="detected-signs">
                        Detected warning signs:{" "}
                        {message.safety.detected_signs
                          .map((sign) =>
                            sign.replaceAll("_", " ")
                          )
                          .join(", ")}
                      </div>
                    )}
                </div>
              );
            })}

            {isThinking && (
              <div className="message-bubble assistant typing">
                HealthEcho is thinking...
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>
        </section>
      )}

      <div className="voice-area">
        {isListening && (
          <p className="listening-label">
            Listening to you...
          </p>
        )}

        <VoiceOrb
          onTranscript={handleTranscript}
          onListeningChange={setIsListening}
          disabled={isThinking || isSpeaking}
        />
      </div>
    </main>
  );
}
