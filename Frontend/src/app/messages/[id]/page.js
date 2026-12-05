'use client';

import { useParams } from 'next/navigation';
import Footer from '@/components/Footer';
import ProtectedRoute from '@/components/ProtectedRoute';
import ConversationView from '@/components/ConversationView';

export default function ConversationPage() {
  const params = useParams();
  return (
    <ProtectedRoute>
      <main className="min-h-screen bg-swapcircle-white">
        <ConversationView conversationId={params?.id} />
        <Footer />
      </main>
    </ProtectedRoute>
  );
}
