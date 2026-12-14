type Draw = (progress: number) => void;
type Setup = (one: (selector: string) => HTMLElement, all: (selector: string) => HTMLElement[]) => Draw;
type Playback = { seek: Draw; play: Draw; stop: () => void };

// Fractions of the sticky travel. Leave the last 30% for reading the result.
const start = 0.06;
const finish = 0.7;

export function attachWalkthroughs(root: HTMLElement) {
  const events = new AbortController();
  const scenes = Array.from(root.querySelectorAll<HTMLElement>('.scene'));
  const reduce = matchMedia('(prefers-reduced-motion:reduce)');
  const clamp = (x: number) => Math.max(0, Math.min(1, x));
  function phase(t: number, start: number, end: number) {
    const x = clamp((t - start) / (end - start));
    return x * x * (3 - 2 * x);
  }
  function fade(el: HTMLElement, value: number) {
    el.style.opacity = String(value);
    el.setAttribute('aria-hidden', String(value < 0.5));
  }
  const walkthroughs = new Map<HTMLElement, Playback>();
  function walkthrough(id: string, duration: number, setup: Setup) {
    const scene = root.querySelector<HTMLElement>('#' + id)!;
    const one = (s: string) => scene.querySelector<HTMLElement>(s)!;
    const all = (s: string) => Array.from(scene.querySelectorAll<HTMLElement>(s));
    const status = one('.status');
    const draw = setup(one, all);
    let value = 0,
      frame = 0;
    function paint(t: number) {
      value = t;
      draw(t);
      const done = phase(t, 0.8, 1);
      fade(status, done);
      status.style.transform = 'translateY(' + (1 - done) * 2 + 'cqw)';
      status.inert = done < 0.5;
    }
    function seek(t: number) {
      cancelAnimationFrame(frame);
      if (value !== t) paint(t);
    }
    function play(target: number) {
      cancelAnimationFrame(frame);
      if (reduce.matches || target === value) {
        paint(target);
        return;
      }
      const from = value,
        startedAt = performance.now();
      function tick(now: number) {
        const fraction = clamp((now - startedAt) / (duration * Math.abs(target - from)));
        paint(from + (target - from) * fraction);
        if (fraction < 1) frame = requestAnimationFrame(tick);
      }
      frame = requestAnimationFrame(tick);
    }
    if (status.matches('button'))
      status.addEventListener(
        'click',
        () => {
          const first = one('.choices button');
          first.click();
          first.focus({ preventScroll: true });
        },
        { signal: events.signal },
      );
    walkthroughs.set(scene, { seek, play, stop: () => cancelAnimationFrame(frame) });
    paint(0);
  }
  walkthrough('format', 1080, (one, all) => {
    const files = all('.source-file'),
      flow = one('.joins use+use');
    const draft = one('.draft'),
      placeholder = one('.skeleton'),
      facts = all('.fact');
    return (t) => {
      files.forEach((el, i) => {
        const pulse = Math.sin(Math.PI * phase(t, 0.05 * i, 0.48 + 0.05 * i));
        el.style.transform = 'translateY(' + pulse * 1.8 + 'cqw) scale(' + (1 - pulse * 0.055) + ')';
        el.style.borderColor = pulse > 0.25 ? 'var(--core)' : '';
      });
      flow.style.strokeDashoffset = String(1 - phase(t, 0.1, 0.56));
      draft.style.transform = 'scale(' + (0.93 + 0.07 * phase(t, 0.32, 0.65)) + ')';
      fade(placeholder, 1 - phase(t, 0.34, 0.48));
      facts.forEach((el, i) => {
        const p = phase(t, 0.43 + i * 0.12, 0.65 + i * 0.12);
        fade(el, p);
        el.style.transform = 'translateY(' + (1 - p) * 2 + 'cqw)';
      });
    };
  });
  walkthrough('read', 1150, (one) => {
    const editor = one('.editor'),
      cursor = one('.cursor'),
      table = one('.editor .table');
    const pdf = one('.print'),
      line = one('.scanner');
    return (t) => {
      const scan = clamp((t - 0.2) / 0.72);
      cursor.style.transform =
        'translate(' + -5 * phase(t, 0, 0.1) + 'cqw,' + (6 - 4 * phase(t, 0, 0.1)) + 'cqw)';
      fade(cursor, 1 - phase(t, 0.13, 0.22));
      table.style.opacity = String(0.38 + 0.62 * phase(t, 0.015, 0.16));
      table.style.clipPath = 'inset(0 0 ' + (1 - phase(t, 0.03, 0.2)) * 46 + '% 0)';
      pdf.style.clipPath = 'inset(0 0 ' + (1 - scan) * 100 + '% 0)';
      pdf.setAttribute('aria-hidden', String(scan < 0.5));
      editor.setAttribute('aria-hidden', String(scan >= 0.5));
      line.style.top = scan * 100 + '%';
      line.style.opacity = String(phase(t, 0.15, 0.22) * (1 - phase(t, 0.89, 0.94)));
    };
  });
  walkthrough('team', 1200, (one, all) => {
    const original = one('.original'),
      strikes = all('.original i'),
      revision = one('.revision');
    const rules = all('.approval .tag'),
      insertions = all('.revision b');
    return (t) => {
      rules.forEach((el, i) => {
        const on = t > 0.09 + i * 0.08;
        el.style.color = on ? 'white' : '';
        el.style.background = on ? 'var(--core)' : '';
      });
      original.style.background = t > 0.03 && t < 0.37 ? 'var(--soft)' : '';
      original.style.color = t > 0.32 ? 'var(--preview-muted)' : '';
      strikes.forEach(
        (el, i) => (el.style.transform = 'scaleX(' + phase(t, 0.14 + i * 0.12, 0.35 + i * 0.12) + ')'),
      );
      fade(revision, phase(t, 0.36, 0.5));
      revision.style.transform = 'translateY(' + (1 - phase(t, 0.36, 0.6)) * 1.5 + 'cqw)';
      insertions.forEach((word, i) => {
        const reveal = phase(t, 0.42 + i * 0.095, 0.58 + i * 0.095);
        word.style.opacity = String(reveal);
        word.style.clipPath = 'inset(0 ' + (1 - reveal) * 100 + '% 0 0)';
      });
    };
  });
  walkthrough('bot', 1100, (one, all) => {
    const rows = all('.agenda-row'),
      answer = one('.answer-line span'),
      dots = one('.answer-line i');
    const shifts = [2, -1, -1];
    let sorted: boolean | undefined;
    return (t) => {
      const move = phase(t, 0.13, 0.76);
      rows.forEach((el, i) => {
        const lift = Math.sin(Math.PI * move);
        el.style.zIndex = String(i === 0 ? 2 : 1);
        el.style.transform =
          'translate(' +
          (i === 0 ? 5 : -4) * lift +
          'cqw,' +
          shifts[i] * 13.8 * move +
          'cqw) scale(' +
          (1 + (i === 0 ? 0.025 : -0.06) * lift) +
          ')';
        el.style.borderColor = i === 0 && lift > 0.03 ? 'var(--core)' : '';
        if (sorted !== move > 0.5)
          el.setAttribute(
            'aria-label',
            1 + i + (move > 0.5 ? shifts[i] : 0) + '번째 일정, ' + el.textContent,
          );
      });
      sorted = move > 0.5;
      dots.style.opacity = String(1 - phase(t, 0.52, 0.65));
      dots.style.transform = 'translateY(' + Math.sin(t * 22) * 0.5 + 'cqw)';
      fade(answer, phase(t, 0.6, 0.87));
    };
  });
  walkthrough('rules', 1120, (one, all) => {
    const marks = all('.flag svg'),
      [prompt, proposal] = all('.note>div');
    return (t) => {
      marks.forEach((mark, i) => {
        mark.style.strokeDashoffset = String(1 - phase(t, 0.02 + i * 0.21, 0.32 + i * 0.21));
      });
      fade(prompt, 1 - phase(t, 0.48, 0.62));
      const reveal = phase(t, 0.61, 0.85);
      fade(proposal, reveal);
      proposal.style.transform = 'translateX(' + (1 - reveal) * 3 + 'cqw)';
    };
  });
  walkthrough('check', 1200, (one, all) => {
    const docs = all('.compare .paper'),
      arrow = one('.compare svg');
    const rows = all('.criterion').map(
      (el) => [el.querySelector('circle')!, el.querySelector('path')!, el.querySelector('span')!] as const,
    );
    return (t) => {
      const align = phase(t, 0, 0.32);
      docs.forEach((el, i) => {
        el.style.transform = 'rotate(' + (i ? 1 : -1) * 4 * (1 - align) + 'deg)';
        el.style.borderColor = align > 0.6 ? '#b9d0ff' : '';
      });
      arrow.style.transform = 'rotate(' + 180 * align + 'deg)';
      rows.forEach(([circle, path, text], i) => {
        const p = phase(t, 0.18 + i * 0.21, 0.43 + i * 0.21);
        circle.style.stroke = p > 0.4 ? 'var(--core)' : '';
        circle.style.fill = p > 0.4 ? (i === 2 ? 'var(--soft)' : 'var(--core)') : 'none';
        path.style.stroke = i === 2 ? 'var(--core)' : 'white';
        path.style.strokeDashoffset = String(1 - p);
        fade(text, p);
        text.style.clipPath = 'inset(0 ' + (1 - p) * 100 + '% 0 0)';
      });
    };
  });
  walkthrough('archive', 1550, (one, all) => {
    const paper = one('.review'),
      owner = one('.owner b'),
      label = one('.review small');
    const memo = one('.review .revision'),
      seal = one('.seal'),
      drawer = one('.filing'),
      records = all('.record');
    return (t) => {
      const fill = phase(t, 0, 0.18),
        stamp = phase(t, 0.25, 0.39),
        file = phase(t, 0.46, 0.8);
      owner.style.clipPath = 'inset(0 ' + 100 * (1 - fill) + '% 0 0)';
      memo.textContent =
        t < 0.35 ? '사용성 테스트를 담당할 팀을 적어 주세요.' : '사용성 테스트 담당 팀을 확인했습니다.';
      label.textContent =
        t < 0.18
          ? '팀장 검토　/　반려 사유'
          : t < 0.35
            ? '수정 완료　/　다시 제출'
            : '팀장 검토　/　승인 완료';
      fade(seal, stamp);
      seal.style.transform = 'rotate(-14deg) scale(' + (1.18 - 0.18 * stamp) + ')';
      paper.style.transform = 'translateY(' + file * 21 + 'cqw) scale(' + (1 - file * 0.42) + ')';
      fade(paper, 1 - phase(t, 0.73, 0.8));
      drawer.style.transform = 'translateY(' + (1 - file) * 53 + 'cqw)';
      records.forEach((el, i) => {
        const p = i === 0 ? phase(t, 0.76, 0.94) : phase(t, 0.55, 0.77);
        fade(el, p);
        el.style.transform = 'translateY(' + (1 - p) * (i === 0 ? -4 : -12.2) + 'cqw)';
      });
    };
  });
  const runs = scenes.map((scene) => {
    const run = scene.parentElement!;
    const playback = walkthroughs.get(scene)!;
    const buttons = scene.querySelectorAll<HTMLButtonElement>('.choices button');
    const demo = scene.querySelector<HTMLElement>('.demo')!;
    const request = scene.querySelector<HTMLElement>('.request span');
    let selected = -1;
    let manualY: number | null = null;

    function select(step: number) {
      if (selected === step) return;
      selected = step;
      buttons.forEach((btn, i) => btn.setAttribute('aria-pressed', String(i === step)));
    }

    buttons.forEach((btn, index) => {
      btn.addEventListener(
        'click',
        () => {
          // A button can jump within the stationary part without moving the card.
          // Keep the scroll position aligned with the chosen example.
          const bounds = run.getBoundingClientRect();
          const card = scene.getBoundingClientRect();
          const travel = bounds.height - card.height;
          const offset = card.top - bounds.top;
          if (!reduce.matches && offset > 0 && offset < travel) {
            const target = index === 0 ? start : finish;
            window.scrollBy({ top: target * travel - offset, behavior: 'instant' });
          }
          manualY = window.scrollY;
          select(index);
          playback.play(index);
        },
        { signal: events.signal },
      );
    });

    function update() {
      if (reduce.matches || manualY === window.scrollY) return;
      manualY = null;
      const bounds = run.getBoundingClientRect();
      if (bounds.bottom <= 0 || bounds.top >= innerHeight) {
        playback.stop();
        return;
      }

      const card = scene.getBoundingClientRect();
      const travel = bounds.height - card.height;
      let progress: number;
      if (travel > 1) {
        // Only displacement inside the sticky track counts, including on reverse scroll.
        const fraction = (card.top - bounds.top) / travel;
        progress = clamp((fraction - start) / (finish - start));
      } else {
        // Very short viewports cannot fit the entire scene. Follow the illustration.
        const art = demo.getBoundingClientRect();
        const fraction = (innerHeight - art.top) / (innerHeight + art.height);
        progress = clamp((fraction - 0.18) / 0.47);
      }
      if (request) {
        const typed = Math.floor(17 * clamp((innerHeight - card.top) / (innerHeight * 0.8)));
        request.style.clipPath = 'inset(0 ' + (1 - typed / 17) * 100 + '% 0 0)';
      }
      playback.seek(progress);
      select(Number(progress >= 0.5));
    }

    function syncMotionPreference() {
      manualY = null;
      if (request) request.style.removeProperty('clip-path');
      playback.seek(0);
      select(0);
    }
    return { run, scene, update, syncMotionPreference };
  });

  function scrollScene() {
    root.style.setProperty('--progress', String(scrollY / Math.max(1, root.scrollHeight - innerHeight)));
    runs.forEach(({ update }) => update());
  }
  let framePending = 0;
  function repaint() {
    if (framePending) return;
    framePending = requestAnimationFrame(() => {
      framePending = 0;
      scrollScene();
    });
  }
  function fitScenes() {
    const fits = runs.map(({ scene }) => !reduce.matches && scene.offsetHeight <= innerHeight + 1);
    runs.forEach(({ run }, i) => run.classList.toggle('pinned', fits[i]));
    repaint();
  }
  const sizes = new ResizeObserver(fitScenes);
  scenes.forEach((scene) => sizes.observe(scene));
  window.addEventListener('scroll', repaint, { passive: true, signal: events.signal });
  window.addEventListener('resize', fitScenes, { signal: events.signal });
  reduce.addEventListener(
    'change',
    () => {
      runs.forEach(({ syncMotionPreference }) => syncMotionPreference());
      fitScenes();
    },
    { signal: events.signal },
  );
  fitScenes();
  scrollScene();

  return () => {
    events.abort();
    sizes.disconnect();
    cancelAnimationFrame(framePending);
    walkthroughs.forEach((demo) => demo.stop());
  };
}
