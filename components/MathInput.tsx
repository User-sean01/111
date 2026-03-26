import React, { useRef, useEffect, useImperativeHandle, forwardRef } from 'react';
// Make sure this import stays at the top so that the custom element is registered
import 'mathlive'; 
import { MathfieldElement, MathfieldOptions } from 'mathlive';

// Expose only the core ref methods to the parent component
export interface MathInputRef {
  setValue: (value: string) => void;
  insert: (text: string, options?: any) => void;
  focus: () => void;
}

interface MathInputProps {
  onChange: (latex: string) => void;
  placeholder?: string;
  disabled?: boolean;
}

const MathInput = forwardRef<MathInputRef, MathInputProps>(({ onChange, placeholder, disabled }, ref) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const mathfieldRef = useRef<MathfieldElement | null>(null);

  // Do not expose toggleVirtualKeyboard anymore; only keep the essential APIs
  useImperativeHandle(ref, () => ({
    setValue: (value: string) => {
      if (mathfieldRef.current) {
        mathfieldRef.current.value = value;
      }
    },
    insert: (text: string, options = {}) => {
      mathfieldRef.current?.insert(text, options);
    },
    focus: () => {
      mathfieldRef.current?.focus();
    },
  }));

  // Initialize the MathfieldElement only once
  useEffect(() => {
    if (!containerRef.current) return;

    // Use an empty options object so Mathlive keeps all its default behavior
    const options: Partial<MathfieldOptions> = {};
    
    const mf = new MathfieldElement(options);
  
    // --- Styling code remains the same ---
    Object.assign(mf.style, {
      width: '100%',
      minHeight: '48px',
      border: 'none',
      outline: 'none',
      background: 'transparent',
      fontSize: '1rem',
      display: 'flex',
      alignItems: 'center',
    });

    mathfieldRef.current = mf;
    containerRef.current.appendChild(mf);

    const handleInput = (evt: Event) => {
      onChange((evt.target as MathfieldElement).value);
    };
    mf.addEventListener('input', handleInput);

    return () => {
      mf.removeEventListener('input', handleInput);
      if (containerRef.current) {
        containerRef.current.innerHTML = '';
      }
    };
  }, [onChange]);

  // Keep mathfield props (disabled, placeholder) in sync with React props
  useEffect(() => {
    if (mathfieldRef.current) {
      mathfieldRef.current.disabled = disabled || false;
      mathfieldRef.current.placeholder = placeholder || '';
    }
  }, [disabled, placeholder]);

  return <div ref={containerRef} className="w-full" />;
});

export default MathInput;