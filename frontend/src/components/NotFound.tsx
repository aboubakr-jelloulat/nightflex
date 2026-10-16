import { useEffect } from 'react';
import { Link } from 'react-router-dom';

export function NotFound() {
  useEffect(() => {
    const previousTitle = document.title;
    document.title = 'Page not found | NIGHTFLEX';
    window.scrollTo(0, 0);
    return () => { document.title = previousTitle; };
  }, []);

  return (
    <section aria-labelledby="not-found-title" className="flex min-h-[55vh] flex-col items-center justify-center px-4 py-12 text-center">
      <p className="nightflex-logo text-8xl text-[#E51D2D] sm:text-9xl">404</p>
      <h1 id="not-found-title" className="mt-6 text-3xl font-bold text-[#F5F5F5] sm:text-4xl">Page not found</h1>
      <p className="mt-4 max-w-md text-base leading-relaxed text-[#9A9AA0]">
        The page you’re looking for doesn’t exist or has been moved.
      </p>
      <Link to="/" className="mt-8 inline-flex min-h-12 items-center justify-center rounded-lg bg-[#E51D2D] px-6 py-3 font-bold text-white transition-colors hover:bg-[#F23545] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white">
        Go to homepage
      </Link>
    </section>
  );
}
