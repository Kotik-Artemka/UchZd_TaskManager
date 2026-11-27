from django.contrib.auth.mixins import LoginRequiredMixin
from django.urls import reverse, reverse_lazy
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from .forms import TaskForm
from .models import Task


class OwnedTasksMixin(LoginRequiredMixin):
    model = Task

    def get_queryset(self):
        return super().get_queryset().filter(owner=self.request.user)


class TaskListView(OwnedTasksMixin, ListView):
    template_name = "tasks/task_list.html"
    paginate_by = 5
    context_object_name = "tasks"

    def get_queryset(self):
        tasks = super().get_queryset()
        status = self.request.GET.get("status")
        self.selected_status = status if status in Task.Status.values else ""
        if self.selected_status:
            return tasks.filter(status=self.selected_status)
        return tasks

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["selected_status"] = self.selected_status
        context["statuses"] = Task.Status.choices
        return context


class TaskDetailView(OwnedTasksMixin, DetailView):
    template_name = "tasks/task_detail.html"


class TaskCreateView(LoginRequiredMixin, CreateView):
    http_method_names = ["get", "post", "head", "options"]
    template_name = "tasks/task_form.html"
    model = Task
    form_class = TaskForm
    success_url = reverse_lazy("tasks:list")

    def form_valid(self, form):
        form.instance.owner = self.request.user
        return super().form_valid(form)


class TaskUpdateView(OwnedTasksMixin, UpdateView):
    http_method_names = ["get", "post", "head", "options"]
    template_name = "tasks/task_form.html"
    form_class = TaskForm

    def get_success_url(self):
        return reverse("tasks:detail", kwargs={"pk": self.object.pk})


class TaskDeleteView(OwnedTasksMixin, DeleteView):
    http_method_names = ["get", "post", "head", "options"]
    template_name = "tasks/task_confirm_delete.html"
    success_url = reverse_lazy("tasks:list")
