"""同步缓存模型：Course / Chapter / Video / VideoAnnotation / Student / StudentCourse / StudentVideoProgress。"""

from shared.infrastructure.db.base import Base


class Course(Base):
    ...


class Chapter(Base):
    ...


class Video(Base):
    ...


class VideoAnnotation(Base):
    ...


class Student(Base):
    ...


class StudentCourse(Base):
    ...


class StudentVideoProgress(Base):
    ...
