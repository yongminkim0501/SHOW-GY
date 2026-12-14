import { useEffect, useState, type ReactNode } from 'react';
import type Quill from 'quill';
import {
  FiAlignLeft,
  FiAlignRight,
  FiAlignCenter,
  FiAlignJustify,
  FiBold,
  FiChevronDown,
  FiCornerUpLeft,
  FiCornerUpRight,
  FiGrid,
  FiMoreHorizontal,
  FiItalic,
  FiList,
  FiUnderline,
} from 'react-icons/fi';
import { FONT_LIST } from './fonts';

interface Props {
  editor: Quill | null;
  disabled: boolean;
  insert: (command: 'table' | 'math') => void;
}

const alignment = { left: FiAlignLeft, center: FiAlignCenter, right: FiAlignRight, justify: FiAlignJustify };

export default function EditorToolbar({ editor, disabled, insert }: Props) {
  const [expanded, setExpanded] = useState(false);
  const [format, setFormat] = useState<Record<string, unknown>>({});
  useEffect(() => {
    if (!editor) return;
    const sync = () => {
      const range = editor.getSelection();
      if (range) setFormat(editor.getFormat(range));
    };
    sync();
    editor.on('editor-change', sync);
    return () => {
      editor.off('editor-change', sync);
    };
  }, [editor]);

  function focus() {
    editor?.focus({ preventScroll: true });
  }

  function apply(name: string, value: string | boolean) {
    if (!editor) return;
    focus();
    editor.format(name, value || false, 'user');
    setFormat(editor.getFormat());
  }

  function button(label: string, icon: ReactNode, action: () => void, pressed?: boolean) {
    return (
      <button
        type="button"
        title={label}
        aria-label={label}
        aria-pressed={pressed}
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => {
          focus();
          action();
        }}
      >
        {icon}
      </button>
    );
  }

  function dropdown(
    name: string,
    label: string,
    options: readonly (readonly [string, string])[],
    icon?: ReactNode,
  ) {
    const value = String(format[name] || '');
    return (
      <label className={`format-select format-${name}`} title={label}>
        {icon ?? options.find(([key]) => key === value)?.[1] ?? '혼합'} <FiChevronDown />
        <select aria-label={label} value={value} onChange={(e) => apply(name, e.target.value)}>
          {options.map(([key, text]) => (
            <option key={key} value={key}>
              {text}
            </option>
          ))}
        </select>
      </label>
    );
  }

  const Align = alignment[format.align as keyof typeof alignment] || FiAlignLeft;
  const color = typeof format.color === 'string' ? format.color : '#172136';
  return (
    <fieldset
      className="editor-tools"
      data-expanded={expanded}
      aria-label="문서 서식"
      disabled={disabled || !editor}
    >
      {button('실행 취소', <FiCornerUpLeft />, () => editor?.history.undo())}
      {button('다시 실행', <FiCornerUpRight />, () => editor?.history.redo())}
      <i />
      {dropdown('header', '문단 스타일', [
        ['', '본문'],
        ['1', '제목 1'],
        ['2', '제목 2'],
        ['3', '제목 3'],
      ])}
      {dropdown('font', '글꼴', [['', '기본 글꼴'], ...FONT_LIST.map((f) => [f.key, f.label] as const)])}
      {dropdown('size', '글자 크기', [
        ['small', '작게'],
        ['', '보통'],
        ['large', '크게'],
        ['huge', '아주 크게'],
      ])}
      <i />
      {button('굵게', <FiBold />, () => apply('bold', !format.bold), !!format.bold)}
      {button('기울임', <FiItalic />, () => apply('italic', !format.italic), !!format.italic)}
      {button('밑줄', <FiUnderline />, () => apply('underline', !format.underline), !!format.underline)}
      <button
        className="tools-more"
        aria-label={expanded ? '서식 접기' : '서식 더보기'}
        aria-expanded={expanded}
        onMouseDown={(e) => e.preventDefault()}
        onClick={() => setExpanded((open) => !open)}
      >
        <FiMoreHorizontal />
      </button>
      <div className="extra-formats">
        <label className="format-color" title="글자 색상">
          <span style={{ borderColor: color }}>A</span>
          <input
            type="color"
            aria-label="글자 색상"
            value={color}
            onChange={(e) => apply('color', e.target.value)}
          />
        </label>
        <i />
        {dropdown(
          'align',
          '정렬',
          [
            ['', '왼쪽 정렬'],
            ['center', '가운데 정렬'],
            ['right', '오른쪽 정렬'],
            ['justify', '양쪽 정렬'],
          ],
          <Align />,
        )}
        {button(
          '글머리 기호',
          <FiList />,
          () => apply('list', format.list !== 'bullet' && 'bullet'),
          format.list === 'bullet',
        )}
        {button(
          '번호 목록',
          '1.',
          () => apply('list', format.list !== 'ordered' && 'ordered'),
          format.list === 'ordered',
        )}
        {dropdown(
          'lineHeight',
          '줄 간격',
          [['', '기본'], ...['1', '1.2', '1.4', '1.6', '1.7', '1.8', '2'].map((n) => [n, n] as const)],
          <>↕ {String(format.lineHeight || '1.7')}</>,
        )}
        <i />
        {button('표 삽입', <FiGrid />, () => insert('table'))}
        {button('수식 삽입', '∑', () => insert('math'))}
      </div>
    </fieldset>
  );
}
