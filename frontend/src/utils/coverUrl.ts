import { API_BASE_URL } from '@/api/base-url';

export const coverUrl = (coverFile: string) => `${API_BASE_URL}/api/v1/covers/${coverFile}`;
