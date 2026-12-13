import Footer from '@/components/Footer';
import ProtectedRoute from '@/components/ProtectedRoute';
import MessagesInbox from '@/components/MessagesInbox';

export const metadata = {
  title: 'Messages | SwapCircle',
};

export default function MessagesPage() {
  return (
    <ProtectedRoute>
      <main className="min-h-screen bg-swapcircle-white">
        <MessagesInbox />
        <Footer />
      </main>
    </ProtectedRoute>
  );
}
