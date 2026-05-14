from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Expense
from .forms import ExpenseForm
from django.db.models import Sum
from datetime import date, timedelta
import csv
from django.http import HttpResponse

# ReportLab imports for PDF
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle

# Smart Category Prediction Dictionary
CATEGORY_PREDICTION_DICT = {
    'pizza': 'Food', 'burger': 'Food', 'restaurant': 'Food', 'grocery': 'Food', 'zomato': 'Food', 'swiggy': 'Food',
    'uber': 'Travel', 'ola': 'Travel', 'bus': 'Travel', 'train': 'Travel', 'flight': 'Travel', 'fuel': 'Travel', 'petrol': 'Travel',
    'recharge': 'Utilities', 'electricity': 'Utilities', 'water': 'Utilities', 'internet': 'Utilities', 'wifi': 'Utilities', 'bill': 'Utilities',
    'movie': 'Entertainment', 'netflix': 'Entertainment', 'prime': 'Entertainment', 'concert': 'Entertainment', 'game': 'Entertainment',
    'doctor': 'Health', 'pharmacy': 'Health', 'medicine': 'Health', 'hospital': 'Health',
    'shirt': 'Shopping', 'shoes': 'Shopping', 'amazon': 'Shopping', 'flipkart': 'Shopping', 'myntra': 'Shopping'
}

def predict_category(description):
    desc_lower = description.lower()
    for keyword, category in CATEGORY_PREDICTION_DICT.items():
        if keyword in desc_lower:
            return category
    return 'Other'

def register(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            messages.success(request, "Registration successful.")
            return redirect('dashboard')
    else:
        form = UserCreationForm()
    return render(request, 'register.html', {'form': form})

def user_login(request):
    if request.user.is_authenticated:
        return redirect('dashboard')
    if request.method == 'POST':
        form = AuthenticationForm(request, data=request.POST)
        if form.is_valid():
            username = form.cleaned_data.get('username')
            password = form.cleaned_data.get('password')
            user = authenticate(username=username, password=password)
            if user is not None:
                login(request, user)
                messages.success(request, f"Welcome back, {username}!")
                return redirect('dashboard')
            else:
                messages.error(request, "Invalid username or password.")
        else:
            messages.error(request, "Invalid username or password.")
    else:
        form = AuthenticationForm()
    return render(request, 'login.html', {'form': form})

def user_logout(request):
    logout(request)
    messages.info(request, "You have successfully logged out.")
    return redirect('login')

@login_required(login_url='login')
def dashboard(request):
    expenses = Expense.objects.filter(user=request.user).order_by('-date')
    all_expenses = expenses
    
    today = date.today()
    total_spent_all = all_expenses.aggregate(Sum('amount'))['amount__sum'] or 0
    total_spent_month = all_expenses.filter(date__year=today.year, date__month=today.month).aggregate(Sum('amount'))['amount__sum'] or 0
    total_spent_today = all_expenses.filter(date=today).aggregate(Sum('amount'))['amount__sum'] or 0
    
    # Filtering logic
    filter_type = request.GET.get('filter')
    if filter_type == 'today':
        expenses = expenses.filter(date=today)
    elif filter_type == 'week':
        start_week = today - timedelta(today.weekday())
        expenses = expenses.filter(date__gte=start_week)
    elif filter_type == 'month':
        expenses = expenses.filter(date__year=today.year, date__month=today.month)

    # Visualization Data (Category-wise sum)
    category_data = expenses.values('category').annotate(total=Sum('amount'))
    chart_labels = [entry['category'] for entry in category_data]
    chart_data = [float(entry['total']) for entry in category_data]

    context = {
        'expenses': expenses,
        'chart_labels': chart_labels,
        'chart_data': chart_data,
        'filter_type': filter_type,
        'total_spent_all': total_spent_all,
        'total_spent_month': total_spent_month,
        'total_spent_today': total_spent_today,
    }
    return render(request, 'dashboard.html', context)

@login_required(login_url='login')
def add_expense(request):
    if request.method == 'POST':
        form = ExpenseForm(request.POST)
        if form.is_valid():
            expense = form.save(commit=False)
            expense.user = request.user
            # Smart Prediction
            if expense.category == 'Other':
                expense.category = predict_category(expense.description)
            expense.save()
            messages.success(request, "Expense added successfully!")
            return redirect('dashboard')
    else:
        form = ExpenseForm()
    return render(request, 'expense_form.html', {'form': form, 'title': 'Add Expense'})

@login_required(login_url='login')
def edit_expense(request, pk):
    expense = get_object_or_404(Expense, pk=pk, user=request.user)
    if request.method == 'POST':
        form = ExpenseForm(request.POST, instance=expense)
        if form.is_valid():
            form.save()
            messages.success(request, "Expense updated successfully!")
            return redirect('dashboard')
    else:
        form = ExpenseForm(instance=expense)
    return render(request, 'expense_form.html', {'form': form, 'title': 'Edit Expense'})

@login_required(login_url='login')
def delete_expense(request, pk):
    expense = get_object_or_404(Expense, pk=pk, user=request.user)
    if request.method == 'POST':
        expense.delete()
        messages.success(request, "Expense deleted successfully!")
        return redirect('dashboard')
    return render(request, 'confirm_delete.html', {'expense': expense})

@login_required(login_url='login')
def export_csv(request):
    response = HttpResponse(content_type='text/csv')
    response['Content-Disposition'] = 'attachment; filename="expenses.csv"'

    writer = csv.writer(response)
    writer.writerow(['Date', 'Description', 'Category', 'Amount', 'Notes'])

    expenses = Expense.objects.filter(user=request.user).order_by('-date')
    for expense in expenses:
        writer.writerow([expense.date, expense.description, expense.category, expense.amount, expense.notes])

    return response

@login_required(login_url='login')
def export_pdf(request):
    response = HttpResponse(content_type='application/pdf')
    response['Content-Disposition'] = 'attachment; filename="expenses.pdf"'

    doc = SimpleDocTemplate(response, pagesize=letter)
    elements = []

    expenses = Expense.objects.filter(user=request.user).order_by('-date')
    data = [['Date', 'Description', 'Category', 'Amount']]
    
    for expense in expenses:
        data.append([str(expense.date), expense.description, expense.category, f"Rs. {expense.amount}"])

    t = Table(data)
    t.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
        ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
        ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
        ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
        ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
        ('GRID', (0, 0), (-1, -1), 1, colors.black)
    ]))
    
    elements.append(t)
    doc.build(elements)
    
    return response

@login_required(login_url='login')
def user_profile(request):
    expenses = Expense.objects.filter(user=request.user)
    total_expenses = expenses.aggregate(Sum('amount'))['amount__sum'] or 0
    total_transactions = expenses.count()
    
    context = {
        'total_expenses': total_expenses,
        'total_transactions': total_transactions,
    }
    return render(request, 'profile.html', context)

