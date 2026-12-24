const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function fillWords(paragraph) {
  const words = paragraph.textContent.trim().split(/\s+/).map((word) => {
    const span = document.createElement("span");
    span.textContent = word;
    return span;
  });
  paragraph.replaceChildren(...words.flatMap((span) => [span, " "]));

  const update = () => {
    const { top, height } = paragraph.getBoundingClientRect();
    const start = window.innerHeight * 0.85;
    const end = window.innerHeight * 0.45 - height;
    const lit = Math.round(((start - top) / (start - end)) * words.length);
    words.forEach((span, index) => span.classList.toggle("dim", index >= lit));
  };
  window.addEventListener("scroll", update, { passive: true });
  window.addEventListener("resize", update);
  update();
}

function countUp(element) {
  const target = Number(element.dataset.count);
  const suffix = element.dataset.suffix || "";
  const began = performance.now();
  const step = (now) => {
    const progress = Math.max(0, Math.min((now - began) / 1400, 1));
    const value = Math.round(target * (1 - (1 - progress) ** 3));
    element.textContent = value.toLocaleString("en-IN") + suffix;
    if (progress < 1) requestAnimationFrame(step);
  };
  requestAnimationFrame(step);
}

if (!still) {
  document.querySelectorAll("[data-words]").forEach(fillWords);
  const seen = new IntersectionObserver((entries) => {
    entries.filter((entry) => entry.isIntersecting).forEach((entry) => {
      seen.unobserve(entry.target);
      countUp(entry.target);
    });
  }, { threshold: 0.6 });
  document.querySelectorAll("[data-count]").forEach((element) => seen.observe(element));
}
