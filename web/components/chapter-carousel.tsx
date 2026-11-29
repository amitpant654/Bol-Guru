import Image from "next/image";
import { courseInfo } from "@/lib/courses";

export type Chapter = { subject: string; label: string; title: string; text: string };

export function ChapterCarousel({ chapters }: { chapters: Chapter[] }) {
  return (
    <div className="course-grid public-courses" aria-label="Chapters">
      {chapters.map((chapter) => {
        const course = courseInfo(chapter.subject);
        return <article className="course-card" key={chapter.title}>
          <div className={`course-cover course-cover-${chapter.subject}`}>
            {course.image && <Image src={course.image} alt="" width={960} height={640} sizes="(max-width: 640px) 100vw, (max-width: 1000px) 50vw, 33vw" />}
          </div>
          <div className="course-body">
            <p className="course-provider">{chapter.label}</p>
            <h3>{chapter.title}</h3>
            <p className="course-description">{chapter.text}</p>
          </div>
        </article>;
      })}
    </div>
  );
}
