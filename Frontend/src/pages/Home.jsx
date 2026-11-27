import Background from "../assets/Background.jpeg";
import Header from "../components/Header";
import VoiceOrb from "../components/VoiceOrb";

export default function Home() {
  return (
    <main
      className="home"
      style={{
        backgroundImage: `url(${Background})`,
      }}
    >
      <div className="overlay"></div>

      <Header />

      <section className="hero-content">
        <h1>
          Your voice, our care.
        </h1>
      </section>

      <VoiceOrb />
    </main>
  );
}