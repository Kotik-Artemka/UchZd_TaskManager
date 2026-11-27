from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from .models import Task


class TaskViewsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.owner = users.create_user(username="student", password="demo-student-password")
        cls.other = users.create_user(username="second")
        cls.admin = users.create_superuser(username="admin")
        cls.tasks = Task.objects.bulk_create([
            Task(owner=cls.owner, title=f"Задача {index}", status=status)
            for index, status in enumerate(
                [Task.Status.TODO] * 6 + [Task.Status.IN_PROGRESS] * 3 + [Task.Status.DONE] * 3
            )
        ])
        Task.objects.filter(owner=cls.owner).update(created_at=timezone.now())
        cls.foreign = Task.objects.create(owner=cls.other, title="Чужая задача")

    def task_url(self, action, task):
        return reverse(f"tasks:{action}", args=[task.pk])

    def test_protected_views_redirect_to_login(self):
        for url in [
            reverse("tasks:list"),
            reverse("tasks:create"),
            *(self.task_url(action, self.tasks[0]) for action in ("detail", "update", "delete")),
        ]:
            with self.subTest(url=url):
                self.assertRedirects(self.client.get(url), f"{reverse('login')}?next={url}")

    def test_login_and_logout(self):
        login = reverse("login")
        self.assertRedirects(self.client.get(reverse("home")), reverse("tasks:list"), fetch_redirect_response=False)
        bad = self.client.post(login, {"username": self.owner.username, "password": "wrong"})
        self.assertTrue(bad.context["form"].errors)
        next_url = self.task_url("detail", self.tasks[0])
        self.assertRedirects(self.client.post(login, {
            "username": self.owner.username, "password": "demo-student-password", "next": next_url,
        }), next_url)
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), login)
        self.assertEqual(self.client.get(next_url).status_code, 302)

    def test_list_contains_only_owned_tasks_in_stable_order(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("tasks:list"), {"status": "unknown"})
        self.assertNotContains(response, self.foreign.title)
        self.assertEqual(list(response.context["tasks"]), self.tasks[-5:][::-1])

    def test_pagination_has_five_five_and_two_results(self):
        self.client.force_login(self.owner)
        for page, count in enumerate([5, 5, 2], start=1):
            with self.subTest(page=page):
                response = self.client.get(reverse("tasks:list"), {"page": page})
                self.assertEqual(len(response.context["tasks"]), count)
                self.assertContains(response, f"Страница {page} из 3")

    def test_filter_runs_before_pagination_and_is_kept_in_links(self):
        self.client.force_login(self.owner)
        response = self.client.get(reverse("tasks:list"), {"status": "todo"})
        self.assertEqual(response.context["paginator"].count, 6)
        self.assertContains(response, "?status=todo&amp;page=2")
        page_two = self.client.get(reverse("tasks:list"), {"status": "todo", "page": 2})
        self.assertEqual(list(page_two.context["tasks"]), self.tasks[:1])

    def test_empty_list_message(self):
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("tasks:list")), "У вас пока нет задач.")

    def test_create_sets_the_owner_and_strips_title(self):
        self.client.force_login(self.owner)
        response = self.client.post(reverse("tasks:create"), {
            "title": "  Новая задача  ", "status": "todo", "owner": self.other.pk,
        })
        self.assertRedirects(response, reverse("tasks:list"))
        task = Task.objects.get(title="Новая задача")
        self.assertEqual(task.owner, self.owner)
        self.assertEqual(task.description, "")

    def test_invalid_forms_show_errors_and_do_not_create_tasks(self):
        self.client.force_login(self.owner)
        for title, status in [("   ", "todo"), ("x" * 151, "todo"), ("Название", "unknown")]:
            with self.subTest(title=title, status=status):
                response = self.client.post(reverse("tasks:create"), {"title": title, "status": status})
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.context["form"].errors)
        self.assertEqual(Task.objects.filter(owner=self.owner).count(), 12)

    def test_detail_and_update_show_current_values_and_keep_owner(self):
        self.client.force_login(self.owner)
        task = self.tasks[0]
        detail = self.task_url("detail", task)
        self.assertContains(self.client.get(detail), task.title)
        response = self.client.post(self.task_url("update", task), {
            "title": "После правки", "description": "Описание", "status": "done", "owner": self.other.pk,
        })
        self.assertRedirects(response, detail)
        task.refresh_from_db()
        self.assertEqual((task.title, task.status, task.owner), ("После правки", "done", self.owner))
        self.assertContains(self.client.get(detail), "Описание")

    def test_delete_requires_confirmation_post(self):
        self.client.force_login(self.owner)
        task = self.tasks[0]
        url = self.task_url("delete", task)
        self.assertContains(self.client.get(url), task.title)
        self.assertContains(self.client.get(url), self.task_url("detail", task))
        self.assertEqual(self.client.delete(url).status_code, 405)
        self.assertTrue(Task.objects.filter(pk=task.pk).exists())
        self.assertRedirects(self.client.post(url), reverse("tasks:list"))
        self.assertFalse(Task.objects.filter(pk=task.pk).exists())

    def test_foreign_task_returns_404_for_reads_and_writes(self):
        for user in (self.owner, self.admin):
            self.client.force_login(user)
            for action in ("detail", "update", "delete"):
                self.assertEqual(self.client.get(self.task_url(action, self.foreign)).status_code, 404)
            for action in ("update", "delete"):
                self.assertEqual(self.client.post(self.task_url(action, self.foreign), {
                    "title": "Попытка изменения", "status": "done",
                }).status_code, 404)
        self.foreign.refresh_from_db()
        self.assertEqual((self.foreign.title, self.foreign.status), ("Чужая задача", "todo"))

    def test_post_forms_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        for url in [
            reverse("login"), reverse("logout"), reverse("tasks:create"),
            self.task_url("update", self.tasks[0]), self.task_url("delete", self.tasks[0]),
        ]:
            with self.subTest(url=url):
                self.assertEqual(client.post(url).status_code, 403)

    def test_admin_sees_tasks_of_both_owners(self):
        self.client.force_login(self.admin)
        response = self.client.get(reverse("admin:app_task_changelist"))
        self.assertContains(response, self.foreign.title)
        self.assertContains(response, self.tasks[0].title)

    def test_removing_owner_also_removes_their_tasks(self):
        self.other.delete()
        self.assertFalse(Task.objects.filter(pk=self.foreign.pk).exists())
