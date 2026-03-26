import React, { useState, useRef, useEffect } from 'react';
import MathInput, { MathInputRef } from './MathInput';

interface FormulaEditorPanelProps {
  onInsert: (latex: string) => void;
  onClose: () => void;
}

const FormulaEditorPanel: React.FC<FormulaEditorPanelProps> = ({ onInsert, onClose }) => {
  const [latex, setLatex] = useState('');
  const mathfieldRef = useRef<MathInputRef>(null);

  useEffect(() => {
    mathfieldRef.current?.focus();
  }, []);

  const handleInsertClick = () => {
    if (latex.trim()) {
      onInsert(latex);
    }
  };

  return (
    <div className="bg-white border border-b-0 border-gray-300 rounded-t-xl shadow-lg p-6">
      <div className="mb-4">
        <p className="text-sm font-semibold text-gray-600 mb-2">Formula Editor</p>
        <div className="p-3 border rounded-lg bg-gray-50 focus-within:ring-2 focus-within:ring-blue-400">
          <MathInput
            ref={mathfieldRef}
            onChange={setLatex}
            placeholder="Compose your formula here..."
          />
        </div>
      </div>
      <div className="flex justify-end gap-3">
        <button
          onClick={onClose}
          className="px-4 py-2 text-sm font-medium text-gray-700 bg-gray-100 rounded-md hover:bg-gray-200 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-gray-500"
        >
          Cancel
        </button>
        <button
          onClick={handleInsertClick}
          disabled={!latex.trim()}
          className="px-4 py-2 text-sm font-medium text-white bg-blue-600 rounded-md hover:bg-blue-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-blue-500 disabled:bg-blue-300 disabled:cursor-not-allowed"
        >
          Insert Formula
        </button>
      </div>
    </div>
  );
};

export default FormulaEditorPanel;