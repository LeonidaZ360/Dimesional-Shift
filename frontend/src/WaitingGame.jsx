import { useEffect, useRef, useState } from "react";

const HIGH_SCORE_KEY = "vid2splat.dinoHigh";

export default function WaitingGame() {
  const canvasRef = useRef(null);
  const [highScore, setHighScore] = useState(() =>
    Number(localStorage.getItem(HIGH_SCORE_KEY) || 0),
  );

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");

    const W = 560;
    const H = 180;
    const GROUND_Y = 146;

    let rafId;
    let lastTime = performance.now();
    let state = "idle"; // 'idle' | 'running' | 'over'
    let score = 0;
    let best = Number(localStorage.getItem(HIGH_SCORE_KEY) || 0);
    let speed = 290;
    let spawnTimer = 1.1;
    let obstacles = [];

    const dino = {
      x: 54,
      y: GROUND_Y - 34,
      w: 26,
      h: 34,
      vy: 0,
      grounded: true,
      ducking: false,
    };

    function resetGame() {
      score = 0;
      speed = 290;
      spawnTimer = 0.9;
      obstacles = [];
      dino.y = GROUND_Y - 34;
      dino.h = 34;
      dino.vy = 0;
      dino.grounded = true;
      dino.ducking = false;
      state = "running";
    }

    function jump() {
      if (state === "idle" || state === "over") {
        resetGame();
        return;
      }
      if (dino.grounded) {
        dino.vy = -520;
        dino.grounded = false;
      }
    }

    function setDuck(active) {
      if (state !== "running") return;
      dino.ducking = active;
      if (active && dino.grounded) {
        dino.h = 20;
        dino.y = GROUND_Y - 20;
      } else if (!active && dino.grounded) {
        dino.h = 34;
        dino.y = GROUND_Y - 34;
      }
    }

    function onKeyDown(e) {
      if (["Space", "ArrowUp", "KeyW"].includes(e.code)) {
        e.preventDefault();
        jump();
      } else if (["ArrowDown", "KeyS"].includes(e.code)) {
        e.preventDefault();
        setDuck(true);
      }
    }

    function onKeyUp(e) {
      if (["ArrowDown", "KeyS"].includes(e.code)) {
        setDuck(false);
      }
    }

    function spawnObstacle() {
      const flying = score > 120 && Math.random() < 0.3;
      if (flying) {
        obstacles.push({
          x: W + 20,
          y: GROUND_Y - 46,
          w: 28,
          h: 16,
          flying: true,
        });
      } else {
        const tall = Math.random() < 0.45;
        const h = tall ? 34 : 22;
        const w = tall ? 18 : 26;
        obstacles.push({
          x: W + 20,
          y: GROUND_Y - h,
          w,
          h,
          flying: false,
        });
      }
    }

    function update(dt) {
      if (state !== "running") return;

      score += dt * 18;
      speed = Math.min(620, 290 + score * 0.35);

      // Dino physics
      dino.vy += 1450 * dt;
      dino.y += dino.vy * dt;
      const targetH = dino.ducking && dino.grounded ? 20 : 34;
      dino.h = targetH;

      if (dino.y >= GROUND_Y - dino.h) {
        dino.y = GROUND_Y - dino.h;
        dino.vy = 0;
        dino.grounded = true;
      }

      // Obstacles
      spawnTimer -= dt;
      if (spawnTimer <= 0) {
        spawnObstacle();
        spawnTimer = Math.max(0.65, 1.45 - speed / 650) + Math.random() * 0.55;
      }

      for (const ob of obstacles) {
        ob.x -= speed * dt;
        // Forgiving hitbox
        const pad = 4;
        if (
          dino.x + pad < ob.x + ob.w - pad &&
          dino.x + dino.w - pad > ob.x + pad &&
          dino.y + pad < ob.y + ob.h - pad &&
          dino.y + dino.h - pad > ob.y + pad
        ) {
          state = "over";
          const finalScore = Math.floor(score);
          if (finalScore > best) {
            best = finalScore;
            localStorage.setItem(HIGH_SCORE_KEY, String(best));
            setHighScore(best);
          }
        }
      }

      obstacles = obstacles.filter((ob) => ob.x + ob.w > -20);
    }

    function draw() {
      ctx.clearRect(0, 0, W, H);

      // Background
      ctx.fillStyle = "#121833";
      ctx.fillRect(0, 0, W, H);

      // Ground line
      ctx.strokeStyle = "#2d3766";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(0, GROUND_Y);
      ctx.lineTo(W, GROUND_Y);
      ctx.stroke();

      // Score HUD
      ctx.fillStyle = "#aab1de";
      ctx.font = "600 12px ui-monospace, Menlo, Consolas, monospace";
      ctx.textAlign = "right";
      ctx.fillText(
        `HI ${String(best).padStart(4, "0")}   ${String(Math.floor(score)).padStart(4, "0")}`,
        W - 14,
        22,
      );

      // Dino
      ctx.fillStyle = "#12946f";
      ctx.beginPath();
      ctx.roundRect(dino.x, dino.y, dino.w, dino.h, 5);
      ctx.fill();
      // Eye
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(dino.x + dino.w - 8, dino.y + 6, 4, 4);

      // Obstacles
      for (const ob of obstacles) {
        ctx.fillStyle = ob.flying ? "#3b4cf2" : "#ff8a3d";
        ctx.beginPath();
        ctx.roundRect(ob.x, ob.y, ob.w, ob.h, 4);
        ctx.fill();
      }

      // Overlay prompts
      ctx.textAlign = "center";
      if (state === "idle") {
        ctx.fillStyle = "#ffffff";
        ctx.font = "600 14px system-ui, sans-serif";
        ctx.fillText(
          "Press Space / Up or Tap to play Splat Runner",
          W / 2,
          H / 2 - 4,
        );
      } else if (state === "over") {
        ctx.fillStyle = "#ffffff";
        ctx.font = "700 15px system-ui, sans-serif";
        ctx.fillText("Crashed! Press Space or Tap to retry", W / 2, H / 2 - 4);
      }
    }

    function loop(now) {
      const dt = Math.min(0.05, (now - lastTime) / 1000);
      lastTime = now;
      update(dt);
      draw();
      rafId = requestAnimationFrame(loop);
    }

    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    rafId = requestAnimationFrame(loop);

    return () => {
      cancelAnimationFrame(rafId);
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
    };
  }, []);

  return (
    <div className="game-box">
      <div className="game-head">
        <span>While you wait — Splat Runner</span>
        <small>Space / Up: Jump · Down: Duck · Best: {highScore}</small>
      </div>
      <canvas
        ref={canvasRef}
        width={560}
        height={180}
        className="game-canvas"
        onClick={() =>
          window.dispatchEvent(new KeyboardEvent("keydown", { code: "Space" }))
        }
      />
    </div>
  );
}
