import { useState } from "react";
import { Mic } from "lucide-react";

export default function VoiceOrb() {
  const [isListening, setIsListening] = useState(false);

  return (
    <button
      className={`voice-orb ${isListening ? "listening" : ""}`}
      aria-label={isListening ? "Stop listening" : "Start speaking"}
      onClick={() => setIsListening((prev) => !prev)}
    >
      <Mic size={28} strokeWidth={2.0} className="mic-icon" />

      {isListening && (
        <div className="sine-wave">
          <svg
            className="sine-wave-svg"
            viewBox="0 0 200 20"
            preserveAspectRatio="none"
          >
            <path
              className="sine-path"
              d="M0,10 C10,0 20,20 30,10 C40,0 50,20 60,10 C70,0 80,20 90,10 C100,0 110,20 120,10 C130,0 140,20 150,10 C160,0 170,20 180,10 C190,0 200,20 210,10"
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