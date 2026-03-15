export type View = 'chat' | 'practice' | 'history' | 'dashboard' | 'syllabus';

export interface User {
  name: string;
  age: number;
  points: number;
}

export interface Message {
  id: string;
  text: string;
  sender: 'user' | 'ai';
  problem?: string;
  isHint?: boolean;
  image?: string; // base64 (no data: prefix)
  image_mime_type?: string; // e.g. image/png, application/pdf
  // Add a new field to display the uploaded image
  uploadedImage?: {
    data: string; // base64 data
    mimeType: string;
    fileName?: string;
  };
}

export interface HistoryItem {
  id: string;
  problem: string;
  date: string;
  accuracy: 'correct' | 'incorrect';
  conversation: Message[];
}

export interface ProgressData {
  overallAccuracy: number;
  topics: { name: string; mastery: number }[];
}

// Payload for sending messages from InputBar → ChatView → service
export type SendMessagePayload =
  | { type: 'text'; content: string; mime_type?: undefined }
  | { type: 'file'; content: string; mime_type: string }
  | { type: 'composite'; text: string; image: string; mimeType: string };

export interface PracticeReportItem {
  question_id: number;
  question_text: string;
  question_type: string;
  options?: Record<string, string> | null;
  correct_answer?: string | null;
  has_image?: boolean;
  generate_diagram?: number;
  // -- New field added for directly transmitting image data --
  imageBase64?: string;
  imageMimeType?: string;
}
