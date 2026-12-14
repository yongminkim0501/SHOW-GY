import { useEffect, useRef, useState, type RefObject } from 'react';
import type Quill from 'quill';
import { releaseEditing, saveDocumentContent } from '../../apis/documentApi';

type SaveState = 'loading' | 'dirty' | 'saving' | 'saved' | 'invalid' | 'error';
interface Options {
  editor: RefObject<Quill>;
  documentId?: number;
  draftKey?: string;
  initialText?: string;
  ready: boolean;
  title: string;
  setTitle: (value: string) => void;
}

// The session draft is scoped to one account and history entry, including reloads.
function draftStorageKey(key: string) {
  const user = JSON.parse(localStorage.getItem('user') || '{}');
  return 'showgy:draft:' + user.user_id + ':' + key;
}

export function useEditorSave({
  editor,
  documentId,
  draftKey,
  initialText,
  ready,
  title,
  setTitle,
}: Options) {
  const [state, setState] = useState<SaveState>('loading');
  const submitted = useRef(false);
  const controls = useRef<{
    change: (newTitle?: string) => void;
    flush: (force?: boolean) => Promise<boolean>;
  } | null>(null);

  useEffect(() => {
    if (!ready || !editor.current || (!documentId && !draftKey)) return;
    const q = editor.current;
    let currentTitle = title;
    let active = true;
    let dirty = false;
    let timer: number | undefined;
    let pending: Promise<boolean> | undefined;
    const report = (next: SaveState) => {
      if (active) setState(next);
    };

    // Serialize PATCHes. Edits made during a save must be sent after it completes.
    async function persist(): Promise<boolean> {
      while (dirty) {
        if (documentId && !currentTitle.trim()) {
          report('invalid');
          return false;
        }
        dirty = false;
        report('saving');
        try {
          const delta = q.getContents();
          if (documentId) {
            const response = await saveDocumentContent(documentId, delta, currentTitle.trim());
            if (response?.status === 'error' || response?.success === false) throw new Error('Save failed');
          } else if (draftKey) {
            sessionStorage.setItem(draftStorageKey(draftKey), JSON.stringify({ title: currentTitle, delta }));
          }
        } catch {
          dirty = true;
          report('error');
          return false;
        }
      }
      report('saved');
      return true;
    }

    function flush(force = false) {
      window.clearTimeout(timer);
      if (force && !pending) dirty = true;
      if (pending) return pending;
      if (!dirty) return Promise.resolve(true);
      pending = persist().finally(() => {
        pending = undefined;
      });
      return pending;
    }
    function change(newTitle?: string) {
      if (newTitle !== undefined) currentTitle = newTitle;
      dirty = true;
      report('dirty');
      window.clearTimeout(timer);
      timer = window.setTimeout(() => void flush(), draftKey ? 250 : 1200);
    }
    if (draftKey) {
      let restored = false;
      try {
        const raw = sessionStorage.getItem(draftStorageKey(draftKey));
        if (raw) {
          const saved = JSON.parse(raw);
          q.setContents(saved.delta);
          currentTitle = saved.title;
          setTitle(currentTitle);
          restored = true;
        }
      } catch {
        // A storage failure must not prevent editing the supplied text.
      }
      if (!restored) {
        q.setText(initialText ?? '');
        change();
      }
    }
    q.history.clear();
    if (!dirty) report('saved');

    const onEdit = () => change();
    const beforeUnload = (event: BeforeUnloadEvent) => {
      if (dirty) void flush();
      if (dirty || (documentId && pending)) {
        event.preventDefault();
        event.returnValue = true;
      }
    };
    const onHidden = () => {
      if (document.hidden) void flush();
    };
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 's') {
        event.preventDefault();
        void flush(true);
      }
    };
    controls.current = { change, flush };
    q.on('text-change', onEdit);
    window.addEventListener('beforeunload', beforeUnload);
    document.addEventListener('visibilitychange', onHidden);
    window.addEventListener('keydown', onKey);
    return () => {
      active = false;
      controls.current = null;
      q.off('text-change', onEdit);
      window.removeEventListener('beforeunload', beforeUnload);
      document.removeEventListener('visibilitychange', onHidden);
      window.removeEventListener('keydown', onKey);
      void flush().then(() => {
        if (documentId && !submitted.current) void releaseEditing({ document_id: String(documentId) }).catch(() => {});
      });
    };
    // The title is initialized on document load. Later changes go through rename().
  }, [editor, documentId, draftKey, ready, initialText, setTitle]);

  return {
    state,
    rename(value: string) {
      setTitle(value);
      controls.current?.change(value);
    },
    markSubmitted() {
      // Releasing the edit would set a submitted document back to pending.
      submitted.current = true;
    },
    save: () => controls.current?.flush(true) ?? Promise.resolve(false),
    beforeLeave: () => controls.current?.flush() ?? Promise.resolve(true),
  };
}
