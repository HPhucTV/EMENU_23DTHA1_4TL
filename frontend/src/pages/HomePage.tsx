import { useQuery } from '@tanstack/react-query';
import { useMemo, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { formatVND } from '../lib/formatters';
import { fetchPublicAreas } from '../services/availabilityApi';
import { fetchPublicMenu, resolveMenuImageUrl } from '../services/menuApi';
import { fetchRestaurantOverview } from '../services/systemApi';

interface SpaceSlide {
  key: string;
  code: string;
  label: string;
  name: string;
  summary: string;
  imageUrl: string;
}

const SPACE_SLIDES: SpaceSlide[] = [
  {
    key: 'sv',
    code: 'KV-SV',
    label: 'KHÔNG GIAN SÂN VƯỜN',
    name: 'Sân vườn',
    summary: 'Khoáng đạt, gần gũi thiên nhiên.',
    imageUrl:
      'https://images.unsplash.com/photo-1517248135467-4c7edcad34c4?auto=format&fit=crop&w=1600&q=80',
  },
  {
    key: 'tt',
    code: 'KV-TT',
    label: 'KHÔNG GIAN TẦNG TRỆT',
    name: 'Tầng trệt',
    summary: 'Ấm cúng cho những bữa ăn sum họp.',
    imageUrl:
      'https://images.unsplash.com/photo-1555396273-367ea4eb4db5?auto=format&fit=crop&w=1600&q=80',
  },
  {
    key: 'vip',
    code: 'KV-VIP',
    label: 'PHÒNG RIÊNG VIP',
    name: 'Phòng riêng VIP',
    summary: 'Riêng tư cho cuộc hẹn đặc biệt.',
    imageUrl:
      'https://images.unsplash.com/photo-1414235077428-338989a2e8c0?auto=format&fit=crop&w=1600&q=80',
  },
];

const FALLBACK_SIGNATURE_DISHES = [
  {
    key: 'VP-MC01',
    name: 'Bò cuốn lá lốt',
    description: 'Thơm lừng lá lốt, đậm đà vị Việt.',
    price_vnd: 185_000,
    image_url:
      'https://images.unsplash.com/photo-1544025162-d76694265947?auto=format&fit=crop&w=900&q=80',
  },
  {
    key: 'VP-KV01',
    name: 'Gỏi ngó sen tôm',
    description: 'Thanh mát, giòn ngọt và đầy sắc màu.',
    price_vnd: 145_000,
    image_url:
      'https://images.unsplash.com/photo-1512058564366-18510be2db19?auto=format&fit=crop&w=900&q=80',
  },
  {
    key: 'VP-MC02',
    name: 'Cơm chiên trái thơm',
    description: 'Vị ngọt tự nhiên, tròn vị sum vầy.',
    price_vnd: 125_000,
    image_url:
      'https://images.unsplash.com/photo-1603133872878-684f208fb84b?auto=format&fit=crop&w=900&q=80',
  },
];

const QUICK_TIME_OPTIONS = [
  '11:00',
  '11:30',
  '12:00',
  '12:30',
  '17:30',
  '18:00',
  '18:30',
  '19:00',
  '19:30',
  '20:00',
  '20:30',
];

const QUICK_GUEST_OPTIONS = [2, 4, 6, 8, 10, 12];

const BOOKING_STEPS = [
  {
    num: '01',
    title: 'Chọn bàn & khung giờ',
    description: 'Chọn ngày, số khách và góc ngồi yêu thích.',
  },
  {
    num: '02',
    title: 'Chọn món trước',
    description: 'Chủ động chọn món để bữa ăn sẵn sàng.',
  },
  {
    num: '03',
    title: 'Đặt cọc & an tâm đến',
    description: 'Xác nhận chỗ ngồi, nhận nhắc lịch tự động.',
  },
];

function getDefaultBookingDateGMT7(): string {
  const now = new Date();
  const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000);
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'Asia/Ho_Chi_Minh',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(tomorrow);
  const y = parts.find((p) => p.type === 'year')?.value ?? '2026';
  const m = parts.find((p) => p.type === 'month')?.value ?? '12';
  const d = parts.find((p) => p.type === 'day')?.value ?? '21';
  return `${y}-${m}-${d}`;
}

export function HomePage() {
  const navigate = useNavigate();

  const [heroIndex, setHeroIndex] = useState(0);
  const [activeSpaceIndex, setActiveSpaceIndex] = useState(0);
  const [quickDate, setQuickDate] = useState(() => getDefaultBookingDateGMT7());
  const [quickTime, setQuickTime] = useState('19:00');
  const [quickGuests, setQuickGuests] = useState(4);
  const [quickAreaId, setQuickAreaId] = useState<string>('');

  const menuQuery = useQuery({
    queryKey: ['home-featured-menu'],
    queryFn: () => fetchPublicMenu(),
    retry: 0,
    staleTime: 60_000,
  });

  const areasQuery = useQuery({
    queryKey: ['home-public-areas'],
    queryFn: () => fetchPublicAreas(),
    retry: 0,
    staleTime: 60_000,
  });

  const overviewQuery = useQuery({
    queryKey: ['restaurant-overview'],
    queryFn: fetchRestaurantOverview,
    retry: 0,
    staleTime: 60_000,
  });

  const featuredDishes = useMemo(() => {
    const liveDishes = (menuQuery.data?.items ?? []).filter(
      (dish) => dish.status === 'available',
    );
    if (liveDishes.length > 0) {
      return liveDishes.slice(0, 3).map((dish, idx) => ({
        key: dish.code || `dish-${dish.id}`,
        name: dish.name,
        description:
          dish.description ||
          FALLBACK_SIGNATURE_DISHES[idx % FALLBACK_SIGNATURE_DISHES.length]
            .description,
        price_vnd: dish.price_vnd,
        image_url:
          resolveMenuImageUrl(dish.image_url) ||
          FALLBACK_SIGNATURE_DISHES[idx % FALLBACK_SIGNATURE_DISHES.length]
            .image_url,
      }));
    }

    const overviewDishes = overviewQuery.data?.signature_dishes ?? [];
    if (overviewDishes.length > 0) {
      return overviewDishes.slice(0, 3).map((dish, idx) => ({
        key: dish.code,
        name: dish.name,
        description: dish.description,
        price_vnd: dish.price_vnd,
        image_url:
          FALLBACK_SIGNATURE_DISHES[idx % FALLBACK_SIGNATURE_DISHES.length]
            .image_url,
      }));
    }

    return FALLBACK_SIGNATURE_DISHES;
  }, [menuQuery.data?.items, overviewQuery.data?.signature_dishes]);

  const areasList = useMemo(() => {
    const liveAreas = areasQuery.data?.items ?? [];
    if (liveAreas.length > 0) {
      return liveAreas.slice(0, 3).map((area, idx) => {
        const preset = SPACE_SLIDES[idx % SPACE_SLIDES.length];
        return {
          id: area.id,
          code: area.code || preset.code,
          name: area.name,
          summary: area.description || preset.summary,
          imageUrl: preset.imageUrl,
        };
      });
    }

    const overviewAreas = overviewQuery.data?.areas ?? [];
    if (overviewAreas.length > 0) {
      return overviewAreas.slice(0, 3).map((area, idx) => {
        const preset = SPACE_SLIDES[idx % SPACE_SLIDES.length];
        return {
          id: null as number | null,
          code: area.code,
          name: area.name,
          summary: area.summary,
          imageUrl: preset.imageUrl,
        };
      });
    }

    return SPACE_SLIDES.map((slide) => ({
      id: null as number | null,
      code: slide.code,
      name: slide.name,
      summary: slide.summary,
      imageUrl: slide.imageUrl,
    }));
  }, [areasQuery.data?.items, overviewQuery.data?.areas]);

  const activeHero = SPACE_SLIDES[heroIndex % SPACE_SLIDES.length];
  const activeSpace = areasList[activeSpaceIndex % areasList.length] ?? areasList[0];

  const handleQuickSearchSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const params = new URLSearchParams({
      date: quickDate,
      time: quickTime,
      guests: String(quickGuests),
    });
    if (quickAreaId) {
      params.set('area_id', quickAreaId);
    }
    navigate(`/booking?${params.toString()}`);
  };

  const handleOpenChatAssistant = () => {
    const trigger = document.querySelector<HTMLButtonElement>(
      'button[aria-label="Mở Trợ lý AI Vườn Phố"]',
    );
    if (trigger) {
      trigger.click();
    } else {
      navigate('/menu');
    }
  };

  return (
    <div>
      {/* 1. Hero toàn chiều rộng theo Figma 01_trang_chu.png */}
      <section className="relative overflow-hidden bg-brand-dark text-white">
        <img
          src={activeHero.imageUrl}
          alt={activeHero.name}
          className="absolute inset-0 h-full w-full object-cover object-center transition-opacity duration-500"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-r from-[#132C20]/90 via-[#1A3B2B]/65 to-[#132C20]/30"
        />
        <div
          aria-hidden="true"
          className="absolute inset-0 bg-gradient-to-t from-[#132C20]/70 via-transparent to-[#132C20]/25"
        />

        <div className="relative mx-auto flex min-h-[500px] max-w-6xl flex-col justify-between px-4 pb-16 pt-16 sm:min-h-[580px] sm:px-6 sm:pb-20 sm:pt-24">
          <div className="max-w-2xl space-y-5">
            <p className="text-[11px] font-medium uppercase tracking-[0.22em] text-stone-200/90">
              Nhà hàng Ẩm thực Vườn Phố
            </p>
            <h1 className="font-serif text-4xl font-normal leading-[1.12] tracking-tight text-white sm:text-6xl">
              Một chốn xanh,
              <br />
              vạn vị thân quen.
            </h1>
            <p className="max-w-lg text-sm leading-relaxed text-stone-200/95 sm:text-base">
              Gác lại nhịp phố, quây quần bên món Việt.
              <br />
              Chọn một góc yêu thích, để Vườn Phố chuẩn bị phần còn lại.
            </p>
            <div className="flex flex-wrap items-center gap-5 pt-3">
              <Link
                to="/booking"
                className="inline-flex min-h-[44px] items-center gap-2 rounded-lg bg-white px-6 py-2.5 text-sm font-medium text-brand-dark shadow-sm transition-colors hover:bg-cream"
              >
                <span>Chọn bàn của bạn</span>
                <span aria-hidden="true">→</span>
              </Link>
              <Link
                to="/menu"
                className="inline-flex min-h-[44px] items-center gap-1.5 text-sm font-medium text-white/95 transition-colors hover:text-amber-100"
              >
                <span>Khám phá thực đơn</span>
                <span aria-hidden="true" className="text-xs">
                  ↗
                </span>
              </Link>
            </div>
          </div>

          <div className="mt-14 flex items-center justify-between text-xs tracking-[0.14em] text-stone-200/85">
            <button
              type="button"
              data-testid="hero-slide-toggle"
              onClick={() =>
                setHeroIndex((prev) => (prev + 1) % SPACE_SLIDES.length)
              }
              className="inline-flex items-center gap-2 font-medium hover:text-white transition-colors"
              title="Chuyển ảnh không gian nhà hàng"
            >
              <span>0{heroIndex + 1} / 0{SPACE_SLIDES.length}</span>
            </button>
            <span className="uppercase">{activeHero.label}</span>
          </div>
        </div>
      </section>

      {/* 2. Thanh tìm bàn nhanh nổi trên mặt đất (Figma 01_trang_chu.png) */}
      <section className="relative z-10 mx-auto -mt-10 max-w-6xl px-4 sm:px-6">
        <form
          onSubmit={handleQuickSearchSubmit}
          data-testid="quick-booking-bar"
          className="grid grid-cols-1 items-end gap-4 rounded-2xl border border-stone-200/70 bg-white p-5 shadow-md sm:grid-cols-2 lg:grid-cols-5 sm:p-6"
        >
          <div>
            <label
              htmlFor="home-quick-date"
              className="block text-[11px] font-medium text-stone-500"
            >
              Ngày dùng bữa
            </label>
            <input
              id="home-quick-date"
              type="date"
              value={quickDate}
              onChange={(event) => setQuickDate(event.target.value)}
              className="mt-1.5 w-full rounded-lg border border-transparent bg-transparent py-1 text-sm font-semibold text-stone-900 focus:border-brand/30 focus:outline-none"
            />
          </div>

          <div>
            <label
              htmlFor="home-quick-time"
              className="block text-[11px] font-medium text-stone-500"
            >
              Giờ đến
            </label>
            <select
              id="home-quick-time"
              value={quickTime}
              onChange={(event) => setQuickTime(event.target.value)}
              className="mt-1.5 w-full rounded-lg border border-transparent bg-transparent py-1 text-sm font-semibold text-stone-900 focus:border-brand/30 focus:outline-none"
            >
              {QUICK_TIME_OPTIONS.map((slot) => (
                <option key={slot} value={slot}>
                  {slot}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="home-quick-guests"
              className="block text-[11px] font-medium text-stone-500"
            >
              Số khách
            </label>
            <select
              id="home-quick-guests"
              value={quickGuests}
              onChange={(event) => setQuickGuests(Number(event.target.value))}
              className="mt-1.5 w-full rounded-lg border border-transparent bg-transparent py-1 text-sm font-semibold text-stone-900 focus:border-brand/30 focus:outline-none"
            >
              {QUICK_GUEST_OPTIONS.map((num) => (
                <option key={num} value={num}>
                  {num} người
                </option>
              ))}
            </select>
          </div>

          <div>
            <label
              htmlFor="home-quick-area"
              className="block text-[11px] font-medium text-stone-500"
            >
              Khu vực
            </label>
            <select
              id="home-quick-area"
              value={quickAreaId}
              onChange={(event) => setQuickAreaId(event.target.value)}
              className="mt-1.5 w-full rounded-lg border border-transparent bg-transparent py-1 text-sm font-semibold text-stone-900 focus:border-brand/30 focus:outline-none"
            >
              <option value="">Tất cả khu vực</option>
              {(areasQuery.data?.items ?? []).map((area) => (
                <option key={area.id} value={String(area.id)}>
                  {area.name}
                </option>
              ))}
            </select>
          </div>

          <button
            type="submit"
            className="inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl bg-brand px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-brand-dark"
          >
            <span>Tìm bàn trống</span>
            <span aria-hidden="true">→</span>
          </button>
        </form>
      </section>

      {/* 3. Chạm vào sự an yên (Figma 01_trang_chu.png) */}
      <section className="mx-auto max-w-6xl px-4 pt-20 sm:px-6">
        <div className="grid grid-cols-1 items-start gap-8 lg:grid-cols-12">
          <div className="lg:col-span-6">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-brand">
              Chạm vào sự an yên
            </p>
            <h2 className="mt-2 font-serif text-3xl font-normal leading-snug text-stone-900 sm:text-4xl">
              Giữa lòng phố,
              <br />
              vẫn có một khu vườn.
            </h2>
          </div>
          <div className="space-y-4 lg:col-span-6 lg:pt-6">
            <p className="text-sm leading-relaxed text-stone-600 sm:text-[15px]">
              Một bữa ăn ngon không chỉ đến từ hương vị. Đó còn là khoảng xanh
              dịu mát, là câu chuyện rôm rả và những người thân thương cùng ngồi
              lại.
            </p>
            <p className="flex flex-wrap items-center gap-3 text-xs font-medium text-stone-700">
              <span>Món Việt thân quen</span>
              <span className="text-stone-300">/</span>
              <span>Không gian xanh</span>
              <span className="text-stone-300">/</span>
              <span>Đặt bàn dễ dàng</span>
            </p>
          </div>
        </div>
      </section>

      {/* 4. Những hương vị muốn sẻ chia (3 thẻ món có ảnh lớn chuẩn Figma) */}
      <section className="mx-auto max-w-6xl px-4 pt-20 sm:px-6">
        <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-end">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-brand">
              Từ căn bếp Vườn Phố
            </p>
            <h2 className="mt-2 font-serif text-3xl font-normal text-stone-900 sm:text-4xl">
              Những hương vị muốn sẻ chia
            </h2>
          </div>
          <Link
            to="/menu"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-brand hover:underline"
          >
            <span>Xem thực đơn</span>
            <span aria-hidden="true">↗</span>
          </Link>
        </div>

        <div className="mt-8 grid grid-cols-1 gap-6 md:grid-cols-3">
          {featuredDishes.map((dish) => (
            <article
              key={dish.key}
              className="group flex flex-col overflow-hidden rounded-2xl border border-stone-200/70 bg-white shadow-sm transition-shadow hover:shadow-md"
            >
              <div className="aspect-[16/10] w-full overflow-hidden bg-brand-soft/60">
                <img
                  src={dish.image_url}
                  alt={dish.name}
                  loading="lazy"
                  className="h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
                />
              </div>
              <div className="flex flex-1 flex-col justify-between p-5">
                <div>
                  <h3 className="text-base font-semibold text-stone-900">
                    {dish.name}
                  </h3>
                  <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-stone-500">
                    {dish.description}
                  </p>
                </div>
                <div className="mt-5 flex items-center justify-between pt-2">
                  <span className="text-sm font-semibold text-stone-900">
                    {formatVND(dish.price_vnd)}
                  </span>
                  <Link
                    to="/menu"
                    aria-label={`Xem món ${dish.name} trong thực đơn`}
                    className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-brand-soft text-xs font-semibold text-brand transition-colors hover:bg-brand hover:text-white"
                  >
                    ↗
                  </Link>
                </div>
              </div>
            </article>
          ))}
        </div>

        <p className="mt-4 text-xs text-stone-400">
          Thực đơn và giá cập nhật trực tiếp theo hệ thống Nhà hàng Ẩm thực Vườn
          Phố (VNĐ).
        </p>
      </section>

      {/* 5. Mỗi cuộc hẹn, một không gian (Figma 01_trang_chu.png) */}
      <section
        id="khong-gian"
        className="mt-20 bg-cream-subtle/85 py-16 sm:py-20"
      >
        <div className="mx-auto grid max-w-6xl grid-cols-1 items-center gap-10 px-4 sm:px-6 lg:grid-cols-12">
          <div className="lg:col-span-7">
            <div className="aspect-[4/3] overflow-hidden rounded-2xl bg-brand-soft shadow-sm">
              <img
                src={activeSpace.imageUrl}
                alt={activeSpace.name}
                loading="lazy"
                className="h-full w-full object-cover transition-all duration-500"
              />
            </div>
          </div>

          <div className="lg:col-span-5">
            <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-brand">
              Chọn một góc cho riêng mình
            </p>
            <h2 className="mt-2 font-serif text-3xl font-normal leading-snug text-stone-900 sm:text-4xl">
              Mỗi cuộc hẹn,
              <br />
              một không gian.
            </h2>

            <div className="mt-8 space-y-2">
              {areasList.map((area, index) => {
                const isSelected = index === activeSpaceIndex;
                return (
                  <button
                    key={area.code}
                    type="button"
                    onClick={() => setActiveSpaceIndex(index)}
                    className={`flex w-full items-start gap-4 rounded-xl px-4 py-3.5 text-left transition-colors ${
                      isSelected
                        ? 'bg-white shadow-sm'
                        : 'hover:bg-white/60'
                    }`}
                  >
                    <span className="mt-0.5 text-xs font-medium text-stone-400">
                      0{index + 1}
                    </span>
                    <div>
                      <h3 className="text-base font-semibold text-stone-900">
                        {area.name}
                      </h3>
                      <p className="mt-0.5 text-xs leading-relaxed text-stone-500">
                        {area.summary}
                      </p>
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </section>

      {/* 6. Một bàn ngon, chỉ ba bước (Figma 01_trang_chu.png) */}
      <section className="mx-auto max-w-6xl px-4 pt-20 sm:px-6">
        <p className="text-[11px] font-semibold uppercase tracking-[0.18em] text-brand">
          Hẹn nhau thật dễ
        </p>
        <h2 className="mt-2 font-serif text-3xl font-normal text-stone-900 sm:text-4xl">
          Một bàn ngon, chỉ ba bước
        </h2>

        <div className="mt-10 grid grid-cols-1 gap-8 md:grid-cols-3">
          {BOOKING_STEPS.map((step) => (
            <div key={step.num} className="flex items-start gap-4">
              <span className="font-serif text-3xl font-normal leading-none text-brand/70">
                {step.num}
              </span>
              <div>
                <h3 className="text-base font-semibold text-stone-900">
                  {step.title}
                </h3>
                <p className="mt-1.5 text-xs leading-relaxed text-stone-500">
                  {step.description}
                </p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* 7. Banner Trợ lý AI Vườn Phố (Figma 01_trang_chu.png) */}
      <section className="mx-auto max-w-6xl px-4 pt-20 sm:px-6">
        <div className="flex flex-col items-start justify-between gap-6 rounded-2xl bg-brand px-8 py-9 text-white sm:px-10 md:flex-row md:items-center">
          <div className="space-y-2.5">
            <p className="text-[11px] font-medium uppercase tracking-[0.2em] text-stone-300">
              Trợ lý AI Vườn Phố
            </p>
            <h2 className="font-serif text-3xl font-normal text-white">
              Chưa biết ăn gì? Cứ hỏi mình.
            </h2>
            <p className="text-sm text-stone-200">
              Gợi ý món theo khẩu vị, ngân sách và hỗ trợ bạn tìm bàn phù hợp.
            </p>
            <p className="pt-1 text-xs text-stone-300/85">
              Tư vấn 24/7 • Thông tin dựa trên dữ liệu nhà hàng
            </p>
          </div>
          <button
            type="button"
            onClick={handleOpenChatAssistant}
            className="inline-flex min-h-[44px] shrink-0 items-center gap-2 rounded-xl bg-white px-6 py-3 text-sm font-medium text-brand-dark shadow-sm transition-colors hover:bg-cream"
          >
            <span>Trò chuyện ngay</span>
            <span aria-hidden="true">↗</span>
          </button>
        </div>
      </section>
    </div>
  );
}
