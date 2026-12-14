import { useLayoutEffect, useRef, useState, type PointerEvent } from 'react';
import { FiList, FiX } from 'react-icons/fi';

const sections = [
  ['format', '양식 기반 작성'],
  ['read', '문서 편집과 PDF'],
  ['team', '팀 스타일'],
  ['bot', 'SHOW-BOT'],
  ['rules', '팀 작성 규칙'],
  ['check', '문서 평가'],
  ['archive', '승인과 보관'],
  ['device', 'PC 사용법'],
  ['mobile', '모바일 사용법'],
  ['ai', 'SHOW-GY 기술'],
] as const;

// Follow the pointer's vertical distance, as in developer-blog's article contents.
function followPointer(event: PointerEvent<HTMLDivElement>) {
  if (event.pointerType !== 'mouse' && event.pointerType !== 'pen') return;
  const items = Array.from(event.currentTarget.querySelectorAll('button'));
  const distances = items.map((item) => {
    const rect = item.getBoundingClientRect();
    return Math.abs(event.clientY - (rect.top + rect.height / 2));
  });
  items.forEach((item, index) => {
    item.style.setProperty('--toc-proximity', String(Math.max(0, 1 - distances[index] / 70)));
  });
}

function resetProximity(event: PointerEvent<HTMLDivElement>) {
  event.currentTarget
    .querySelectorAll('button')
    .forEach((item) => item.style.removeProperty('--toc-proximity'));
}

export default function PageContents() {
  const [active, setActive] = useState(0);
  const [visible, setVisible] = useState(false);
  const [open, setOpen] = useState(false);
  const menu = useRef<HTMLElement>(null);
  const toggle = useRef<HTMLButtonElement>(null);
  const stops = useRef<number[]>([]);

  useLayoutEffect(() => {
    // Track the stationary wrappers. Sticky scenes themselves move inside these.
    const targets = sections.map(([id]) => {
      const element = document.getElementById(id)!;
      return element.closest<HTMLElement>('.scene-run') ?? element;
    });
    // The footer marks the end of the contents without adding a menu item.
    const footer = document.getElementById('about')!;
    targets.push(footer);
    let frame = 0;
    function update() {
      frame = 0;
      const y = window.scrollY;
      const current = stops.current.reduce((index, stop, i, all) => {
        if (!i) return index;
        // Switch halfway through the incoming viewport, even for short footer sections.
        const lead = Math.min(innerHeight / 2, (stop - all[i - 1]) / 2);
        return y >= stop - lead ? i : index;
      }, 0);
      const inContents = y >= Math.floor(stops.current[0]) && current < sections.length;
      setVisible(inContents);
      if (inContents) setActive(current);
      else setOpen(false);
    }
    function schedule() {
      if (!frame) frame = requestAnimationFrame(update);
    }
    function measure() {
      const end = Math.max(0, document.documentElement.scrollHeight - innerHeight);
      const lastSection = end - footer.offsetHeight;
      stops.current = targets.map((element) => {
        const top = window.scrollY + element.getBoundingClientRect().top;
        // Keep the technology section in view without scrolling into the footer.
        return Math.min(top, element === footer ? end : lastSection);
      });
      schedule();
    }
    const observer = new ResizeObserver(measure);
    targets.forEach((element) => observer.observe(element));
    observer.observe(document.getElementById('atlas')!);
    window.addEventListener('resize', measure);
    window.addEventListener('scroll', schedule, { passive: true });
    measure();
    return () => {
      cancelAnimationFrame(frame);
      observer.disconnect();
      window.removeEventListener('resize', measure);
      window.removeEventListener('scroll', schedule);
    };
  }, []);

  useLayoutEffect(() => {
    if (!open) return;
    const closeOutside = (event: globalThis.PointerEvent) => {
      if (!menu.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener('pointerdown', closeOutside);
    return () => document.removeEventListener('pointerdown', closeOutside);
  }, [open]);

  function jump(index: number) {
    window.scrollTo({ top: stops.current[index], behavior: 'instant' });
    if (open) toggle.current?.focus({ preventScroll: true });
    setOpen(false);
  }

  useLayoutEffect(() => {
    // Keep the contents mounted for the fade, but stop clicks and tabbing immediately.
    menu.current!.inert = !visible;
  }, [visible]);

  return (
    <nav
      ref={menu}
      className="page-contents"
      aria-label="페이지 목차"
      data-visible={visible}
      data-open={open}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(event) => {
        if (event.key === 'Escape' && open) {
          setOpen(false);
          toggle.current?.focus({ preventScroll: true });
        }
      }}
    >
      <button
        className="toc-toggle"
        ref={toggle}
        aria-controls="intro-contents"
        aria-expanded={open}
        aria-label={open ? '목차 닫기' : '목차 열기, 현재 ' + sections[active][1]}
        onClick={() => setOpen((value) => !value)}
      >
        {open ? <FiX /> : <FiList />}
      </button>
      <div
        id="intro-contents"
        onPointerMove={followPointer}
        onPointerLeave={resetProximity}
        onPointerCancel={resetProximity}
      >
        {sections.map(([id, title], index) => (
          <button
            key={id}
            aria-controls={id}
            aria-current={active === index ? 'location' : undefined}
            onClick={() => jump(index)}
          >
            {title}
          </button>
        ))}
      </div>
    </nav>
  );
}
