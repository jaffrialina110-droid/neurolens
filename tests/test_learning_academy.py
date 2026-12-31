import unittest
from dataclasses import replace
from modules.learning_academy import (LearningCourse,CourseEnrollment,LearningCredential,
 validate_course,public_courses,search_courses,validate_enrollment,validate_credential,learning_pathway)

class LearningAcademyTests(unittest.TestCase):
 def setUp(self):
  self.course=LearningCourse("c1","Cognitive Neuroscience Foundations","Example Academy","Introduction to brain and behaviour","cognitive neuroscience","introductory","self_paced",12,"English",(),("Explain core concepts","Read research papers"),"https://academy.example/course","published",True)
 def test_valid_course(self): self.assertEqual(validate_course(self.course),[])
 def test_published_course_requires_outcomes(self): self.assertTrue(validate_course(replace(self.course,learning_outcomes=())))
 def test_invalid_duration_and_url(self):
  self.assertTrue(validate_course(replace(self.course,duration_hours=0,source_url="http://academy.example")))
 def test_public_catalogue_excludes_draft(self):
  self.assertEqual(len(public_courses([self.course,replace(self.course,course_id="c2",state="draft")])),1)
 def test_search_filters(self):
  advanced=replace(self.course,course_id="c2",title="Advanced Methods",level="advanced")
  self.assertEqual([x.course_id for x in search_courses([self.course,advanced],level="introductory")],["c1"])
 def test_enrollment_completion_requires_passed_assessment(self):
  item=CourseEnrollment("en1","c1","learner1","completed",100,"passed","2099-01-01","2099-02-01")
  self.assertEqual(validate_enrollment(item,{"c1"}),[])
  self.assertTrue(validate_enrollment(replace(item,assessment_status="not_passed"),{"c1"}))
 def test_enrollment_rejects_progress_out_of_range(self):
  self.assertTrue(validate_enrollment(CourseEnrollment("en1","c1","l1",progress_percent=110),{"c1"}))
 def test_credential_requires_known_enrollment_and_verifier(self):
  item=LearningCredential("cr1","en1","Completion Certificate","Example Academy","2099-02-01","issued","","")
  self.assertTrue(validate_credential(item,{"en1"}))
  self.assertEqual(validate_credential(replace(item,verified_by="reviewer1"),{"en1"}),[])
 def test_learning_pathway_groups_levels(self):
  advanced=replace(self.course,course_id="c2",level="advanced")
  self.assertEqual(len(learning_pathway([self.course,advanced])["advanced"]),1)

if __name__=="__main__": unittest.main()
