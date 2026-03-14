import React, { useState, useRef, useCallback, useEffect } from 'react';
import { SendMessagePayload } from '../types';
import ImagePreview from './ImagePreview';
import FormulaEditorPanel from './FormulaEditorPanel';
import { CalculatorIcon } from './Icons';
import katex from 'katex';

// -- Auxiliary function --

// Serialization: Convert the HTML content of the editor back to plain text +LaTeX format
function serialize(container: HTMLElement): string {
  let output = '';
  container.childNodes.forEach(node => {
    if (node.nodeType === Node.TEXT_NODE) {
      output += node.textContent;
    } else if (node.nodeType === Node.ELEMENT_NODE) {
      const el = node as HTMLElement;
      if (el.tagName === 'SPAN' && el.dataset.latex) {
        output += `$${el.dataset.latex}$`;
      } else if (el.tagName === 'BR') {
        output += '\n';
      } else {
        // Recursively handle other possible nested elements, such as <div> or <p>
        output += serialize(el);
      }
    }
  });
  return output;
}

// Save the cursor position
function saveSelection(containerEl: HTMLElement): { start: number, end: number } | null {
  const selection = window.getSelection();
  if (!selection || selection.rangeCount === 0) return null;
  const range = selection.getRangeAt(0);
  if (!containerEl.contains(range.startContainer) || !containerEl.contains(range.endContainer)) return null;

  let charCount = 0;
  let start = -1, end = -1;

  function walk(node: Node) {
    if (start !== -1 && end !== -1) return;

    if (node === range.startContainer) start = charCount + range.startOffset;
    if (node === range.endContainer) end = charCount + range.endOffset;

    if (node.nodeType === Node.TEXT_NODE) {
      charCount += node.textContent?.length || 0;
    } else {
      node.childNodes.forEach(walk);
    }
  }

  walk(containerEl);
  return { start, end };
}

// Restore the cursor position
function restoreSelection(containerEl: HTMLElement, savedSel: { start: number, end: number }) {
  let charCount = 0;
  let startNode: Node | null = null, startOffset = 0;
  let endNode: Node | null = null, endOffset = 0;

  function walk(node: Node) {
    if (startNode && endNode) return;

    if (node.nodeType === Node.TEXT_NODE) {
      const nextCharCount = charCount + (node.textContent?.length || 0);
      if (!startNode && savedSel.start >= charCount && savedSel.start <= nextCharCount) {
        startNode = node;
        startOffset = savedSel.start - charCount;
      }
      if (!endNode && savedSel.end >= charCount && savedSel.end <= nextCharCount) {
        endNode = node;
        endOffset = savedSel.end - charCount;
      }
      charCount = nextCharCount;
    } else {
      node.childNodes.forEach(walk);
    }
  }

  walk(containerEl);

  if (startNode && endNode) {
    const newRange = document.createRange();
    newRange.setStart(startNode, startOffset);
    newRange.setEnd(endNode, endOffset);
    const selection = window.getSelection();
    if (selection) {
      selection.removeAllRanges();
      selection.addRange(newRange);
    }
  }
}


// --- Icon Component  ---
const MicrophoneIcon: React.FC<{ className?: string }> = ({ className = "w-4 h-4" }) => ( <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M19 11a7 7 0 01-7 7m0 0a7 7 0 01-7-7m7 7v4m0 0H8m4 0h4m-4-8a3 3 0 01-3-3V5a3 3 0 116 0v6a3 3 0 01-3 3z" /></svg> );
const PaperClipIcon: React.FC<{ className?: string }> = ({ className = "w-4 h-4" }) => ( <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15.172 7l-6.586 6.586a2 2 0 102.828 2.828l6.414-6.586a4 4 0 00-5.656-5.656l-6.415 6.585a6 6 0 108.486 8.486L20.5 13" /></svg> );
const PaperAirplaneIcon: React.FC<{ className?: string }> = ({ className = "w-4 h-4" }) => ( <svg className={className} fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" /></svg> );

// --- Type defines  ---
declare global { interface Window { SpeechRecognition: any; webkitSpeechRecognition: any; } }
interface InputBarProps { onSendMessage: (payload: SendMessagePayload) => void; isLoading: boolean; disabledReason?: string; }

// --- Main Component ---
const InputBar: React.FC<InputBarProps> = ({ onSendMessage, isLoading, disabledReason: propDisabledReason }) => {
  const [text, setText] = useState(''); // Plain text state, as a single data source
  const [uploadedFile, setUploadedFile] = useState<{ data: string; mimeType: string; fileName: string; } | null>(null);
  const [isRecognizing, setIsRecognizing] = useState(false);
  const [recognition, setRecognition] = useState<any>(null);
  const [showFormulaEditor, setShowFormulaEditor] = useState(false);
  
  const fileInputRef = useRef<HTMLInputElement>(null);
  const editorRef = useRef<HTMLDivElement>(null); // Replace textareaRef

  const token = (typeof window !== 'undefined') ? (localStorage.getItem('token') || '') : '';
  const internalDisabledReason = !token ? 'Please login to send messages' : (isLoading ? 'AI is responding...' : '');
  const disabledReason = propDisabledReason !== undefined ? propDisabledReason : internalDisabledReason;

  // Core logic: Re-render the editor content when the plain text state changes
  useEffect(() => {
    const editor = editorRef.current;
    if (!editor) return;

    const savedSelection = saveSelection(editor);

    // Rendering logic: Convert plain text to HTML
    const html = text.replace(/\$([^$]+)\$/g, (match, latex) => {
      try {
        const rendered = katex.renderToString(latex, { throwOnError: false, displayMode: false });
        // Use contentEditable=false to make the formula an inseparable whole
        return `<span contentEditable="false" data-latex="${latex.replace(/"/g, '&quot;')}">${rendered}</span>`;
      } catch (e) {
        return match; // If rendering fails, return the original text
      }
    });

    editor.innerHTML = html;

    if (savedSelection) {
      restoreSelection(editor, savedSelection);
    }
  }, [text]);

  // Input processing: When the user inputs in the editor, serialize the content and update the plain text state
  const handleInput = () => {
    const editor = editorRef.current;
    if (editor) {
      const newText = serialize(editor);
      // Update the status directly and trigger the useEffect to re-render
      setText(newText);
    }
  };

  const handleSubmit = useCallback(() => {
    if (isLoading || disabledReason) return;

    if (uploadedFile) {
      onSendMessage({ type: 'file', content: uploadedFile.data, mime_type: uploadedFile.mimeType });
      setUploadedFile(null);
      setText('');
    } else if (text.trim()) {
      onSendMessage({ type: 'text', content: text });
      setText('');
    }
  }, [onSendMessage, text, uploadedFile, isLoading, disabledReason]);

  const handleInsertFormula = (latex: string) => {
    const editor = editorRef.current;
    if (!editor) return;

    const selection = saveSelection(editor) || { start: text.length, end: text.length };
    const formulaToInsert = ` $${latex.trim()}$ `;
    const newText = text.substring(0, selection.start) + formulaToInsert + text.substring(selection.end);
    
    setText(newText);
    setShowFormulaEditor(false);

    // Set the cursor position asynchronously
    setTimeout(() => {
      const newCursorPosition = selection.start + formulaToInsert.length;
      restoreSelection(editor, { start: newCursorPosition, end: newCursorPosition });
      editor.focus();
    }, 0);
  };

  const handleFileUpload = async (event: React.ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (file) {
      // Check the file size (5MB limit)
      if (file.size > 5 * 1024 * 1024) {
        alert('File size should be less than 5MB');
        return;
      }

      // Check the file type
      const allowedTypes = ['image/jpeg', 'image/png', 'image/gif', 'image/webp', 'application/pdf'];
      if (!allowedTypes.includes(file.type)) {
        alert('Please upload an image (JPEG, PNG, GIF, WebP) or PDF file');
        return;
      }

      const reader = new FileReader();
      reader.onloadend = () => {
        const base64String = reader.result as string;
        const pureBase64 = base64String.split(',')[1];
        
        setUploadedFile({
          data: pureBase64,
          mimeType: file.type,
          fileName: file.name
        });
      };
      reader.readAsDataURL(file);
    }
    // Reset file input
    event.target.value = '';
  };

  const removeUploadedFile = () => {
    setUploadedFile(null);
  };

  const setupSpeechRecognition = useCallback(() => {
    const SpeechRecognition = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (SpeechRecognition) {
      const recognition = new SpeechRecognition();
      recognition.continuous = false;
      recognition.interimResults = false;
      recognition.lang = 'en-US';

      recognition.onstart = () => {
        setIsRecognizing(true);
      };

      recognition.onresult = (event: any) => {
        const transcript = event.results[0][0].transcript;
        setText(prev => prev + (prev ? ' ' : '') + transcript);
      };

      recognition.onerror = (event: any) => {
        console.error('Speech recognition error:', event.error);
        setIsRecognizing(false);
      };

      recognition.onend = () => {
        setIsRecognizing(false);
      };

      setRecognition(recognition);
    }
  }, []);

  useEffect(() => {
    setupSpeechRecognition();
  }, [setupSpeechRecognition]);

  const toggleVoiceRecognition = () => {
    if (!recognition) {
      alert('Speech recognition is not supported in your browser.');
      return;
    }

    if (isRecognizing) {
      recognition.stop();
    } else {
      recognition.start();
    }
  };

  return (
    <div className="w-full">
      {showFormulaEditor && (
        <FormulaEditorPanel
          onInsert={handleInsertFormula}
          onClose={() => setShowFormulaEditor(false)}
        />
      )}
      <div className={`w-full flex items-start gap-2 p-2 border border-gray-300 rounded-2xl ${showFormulaEditor ? 'rounded-b-none' : ''} bg-white focus-within:ring-2 focus-within:ring-[#3DADFF] focus-within:border-transparent`}>
        {uploadedFile && (
          <div className="flex items-center gap-2 p-3 bg-gray-50 rounded-lg">
            <ImagePreview 
              image={uploadedFile} 
              onRemove={removeUploadedFile} 
              className="flex-shrink-0"
              imgClassName="max-h-60 max-w-[40rem]" 
            />
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-700 truncate">{uploadedFile.fileName}</p>
              <p className="text-xs text-gray-500">Ready to send</p>
            </div>
          </div>
        )}

        {/* Replace it with contentEditable div */}
        <div
          ref={editorRef}
          contentEditable={!disabledReason}
          onInput={handleInput}
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              handleSubmit();
            }
          }}
          className="w-full max-h-40 p-3 pr-4 outline-none overflow-y-auto whitespace-pre-wrap break-words"
          data-placeholder={disabledReason || "Type your message..."}
        />
        
        <button onClick={handleSubmit} disabled={!!disabledReason || (!text.trim() && !uploadedFile)} className="p-3 mt-1 bg-[#3DADFF] text-white rounded-full hover:bg-[#0897FF] transition-colors disabled:opacity-50 disabled:cursor-not-allowed self-start">
          <PaperAirplaneIcon className="w-5 h-5" />
        </button>
      </div>

      <div className="flex items-center justify-between mt-2">
        <div className="flex items-center gap-2">
          {/* 1. increase button padding and icon size */}
          <button onClick={() => fileInputRef.current?.click()} disabled={!!disabledReason} className="p-3 text-gray-500 hover:text-[#3DADFF] hover:bg-blue-100 rounded-full transition-colors disabled:opacity-50 disabled:cursor-not-allowed" title={disabledReason || "Upload image or PDF"}>
            <PaperClipIcon className="w-7 h-7" />
          </button>
          <input type="file" ref={fileInputRef} onChange={handleFileUpload} className="hidden" accept="image/*,application/pdf" />
          {/* 2. increase button padding and icon size */}
          <button onClick={toggleVoiceRecognition} disabled={!!disabledReason} className={`p-3 rounded-full transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${isRecognizing ? 'text-red-500 bg-red-100 animate-pulse' : 'text-gray-500 hover:text-[#3DADFF] hover:bg-blue-100'}`} title={disabledReason || (isRecognizing ? "Stop listening" : "Start voice input")}>
            <MicrophoneIcon className="w-7 h-7" />
          </button>
          {/* 3. increase button padding and icon size */}
          <button onClick={() => setShowFormulaEditor(!showFormulaEditor)} className={`p-3 rounded-full transition-colors ${showFormulaEditor ? 'bg-blue-100 text-blue-600' : 'text-gray-500 hover:text-[#3DADFF]'}`} title="Math Symbol Keyboard">
            <CalculatorIcon className="w-7 h-7" />
          </button>
        </div>
        {disabledReason && (<p className="text-xs text-gray-500 text-center">{disabledReason}</p>)}
      </div>
    </div>
  );
};

export default InputBar;