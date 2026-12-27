import axios from 'axios';
import { httpClient } from '../lib/http';
import type {
  ChatFeedbackRequest,
  ChatFeedbackResponse,
  ChatHealthResponse,
  ChatMessageRequest,
  ChatMessageResponse,
  ChatSessionCreateRequest,
  ChatSessionCreateResponse,
  ChatSessionDetailResponse,
  ChatSessionMessagesResponse,
} from '../types/chat';

export async function fetchChatHealth(): Promise<ChatHealthResponse> {
  const { data } = await httpClient.get<ChatHealthResponse>('/api/v1/chat/health', {
    timeout: 10000,
    validateStatus: (code) => code === 200 || code === 503,
  });
  return data;
}

export async function createChatSession(
  payload: ChatSessionCreateRequest = { channel: 'web', locale: 'vi-VN' },
): Promise<ChatSessionCreateResponse> {
  const { data } = await httpClient.post<ChatSessionCreateResponse>(
    '/api/v1/chat/sessions',
    payload,
    { timeout: 10000 },
  );
  return data;
}

export async function fetchChatSessionDetail(
  sessionId: string,
): Promise<ChatSessionDetailResponse> {
  const { data } = await httpClient.get<ChatSessionDetailResponse>(
    `/api/v1/chat/sessions/${sessionId}`,
    { timeout: 10000 },
  );
  return data;
}

export async function fetchChatSessionMessages(
  sessionId: string,
  limit = 50,
): Promise<ChatSessionMessagesResponse> {
  const { data } = await httpClient.get<ChatSessionMessagesResponse>(
    `/api/v1/chat/sessions/${sessionId}/messages`,
    {
      params: { limit },
      timeout: 10000,
    },
  );
  return data;
}

export async function sendChatMessage(
  payload: ChatMessageRequest,
): Promise<ChatMessageResponse> {
  const { data } = await httpClient.post<ChatMessageResponse>(
    '/api/v1/chat/messages',
    payload,
    { timeout: 75000 },
  );
  return data;
}

export async function submitChatFeedback(
  messageId: number,
  payload: ChatFeedbackRequest,
): Promise<ChatFeedbackResponse> {
  const { data } = await httpClient.post<ChatFeedbackResponse>(
    `/api/v1/chat/messages/${messageId}/feedback`,
    payload,
    { timeout: 10000 },
  );
  return data;
}

export function extractChatApiError(error: unknown): {
  code: string | null;
  status: number | null;
  message: string;
} {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status ?? null;
    const rawData = error.response?.data as
      | {
          error?: { code?: string; message?: string };
          detail?: { code?: string; message?: string } | string;
        }
      | undefined;

    if (rawData?.error?.message) {
      return {
        code: rawData.error.code ?? null,
        status,
        message: rawData.error.message,
      };
    }

    if (typeof rawData?.detail === 'string') {
      return { code: null, status, message: rawData.detail };
    }

    if (rawData?.detail?.message) {
      return {
        code: rawData.detail.code ?? null,
        status,
        message: rawData.detail.message,
      };
    }

    if (error.code === 'ECONNABORTED') {
      return {
        code: 'MODEL_TIMEOUT',
        status,
        message:
          'Trợ lý AI phản hồi lâu hơn dự kiến. Bạn có thể xem Thực đơn hoặc Đặt bàn trực tiếp nhé.',
      };
    }
  }

  return {
    code: null,
    status: null,
    message:
      'Không thể kết nối tới Trợ lý AI lúc này. Bạn có thể dùng Thực đơn hoặc Đặt bàn trực tiếp bên dưới.',
  };
}
